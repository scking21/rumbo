"""Export disjoint, independently replayable longitudinal checkpoints."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

import benchmark as b
import evidence as e
import runner as r

LABELS = ("1049", "1149", "1249", "1349", "1449", "1549", "1649", "1750")
FINAL = LABELS[-1]
DAY = "2026-12-02"


def cutoff(label):
    if label == FINAL:
        return r.instant(r.LAST)
    return r.instant(f"{DAY}T{label[:2]}:46:30Z")


def schedule(label):
    return r.instant(f"{DAY}T{label[:2]}:{label[2:]}:00Z")


def summaries(j, asof):
    s = j.summary(asof)
    outcomes = {model: e.score(j.counts, f"overall/unseen/{model}") for model in e.STRUCTURED}
    totals = {"public_snapshot": s, "originals": j.next_seed, "deletions": e.validated(j),
              "unseen_outcomes": outcomes}
    return totals


def members(path):
    with gzip.open(path / "events.jsonl.gz", "rt") as inp:
        for line in inp:
            yield json.loads(line)


def replay(item):
    result = b.run_batch(item["seed"], item["count"])
    fields = r.batch_result(result, item["count"])
    e.require(all(item[k] == v for k, v in fields.items()), "regenerated batch mismatch")
    return item["count"]


FILES = ("events.jsonl.gz", "progress.json", "example.json")


def example(label, first, last):
    if last <= first:
        return None
    key = hashlib.sha256(("dispatch-checkpoint-example-v1/" + label).encode()).digest()
    seed = first + int.from_bytes(key, "big") % (last-first)
    raw, _ = b.trial(seed)
    return raw


def export(data, root, label):
    e.require(label in LABELS, "unknown checkpoint")
    destination = root / label
    if destination.exists():
        manifest = r.read(destination / "manifest.json")
        e.require(manifest["label"] == label, "existing checkpoint label mismatch")
        for name in FILES:
            e.require(e.sha_file(destination / name) == manifest["file_sha256"][name], "altered prior export")
        return manifest
    root.mkdir(parents=True, exist_ok=True)
    index = LABELS.index(label)
    prev_sha = None
    start_receipt = start_seed = 0
    if index:
        prev = root / LABELS[index-1] / "manifest.json"
        prior = r.read(prev)
        prev_sha = e.sha_file(prev)
        start_receipt = prior["event_interval"][1]
        start_seed = prior["seed_interval"][1]
    e.require(time.time_ns() >= cutoff(label), "checkpoint not mature")
    if label == FINAL:
        j, _, final = e.verified_final(data)
        boundary = max(cutoff(label), j.last_wall)
    else:
        boundary = cutoff(label)
        j, _ = r.load(data, asof=boundary)
        final = None
    prefix, _ = r.load(data, cutoff_events=start_receipt)
    if index:
        e.require(prefix.head == prior["head_sha256"] and prefix.next_seed == start_seed, "prior prefix mismatch")
    elapsed_cpu = elapsed_wall = regenerated = 0
    with tempfile.TemporaryDirectory(dir=data.parent, prefix="preparing-checkpoint-") as tmp:
        stage = Path(tmp) / label
        stage.mkdir()
        with (stage / "events.jsonl.gz").open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as out:
                for seq in range(start_receipt, j.events):
                    item = r.read(data / "events" / f"{seq:08d}.json")
                    if item["kind"] == "benchmark":
                        before = r.stamp()
                        regenerated += replay(item)
                        after = r.stamp()
                        elapsed_wall += after[1]-before[1]
                        elapsed_cpu += after[2]-before[2]
                    prefix.absorb(item)
                    out.write(r.encoded(item) + b"\n")
        e.require(prefix.head == j.head and prefix.counts == j.counts, "increment fails to reproduce live prefix")
        e.require(regenerated == j.next_seed-start_seed, "increment replay count")
        progress = summaries(j, boundary)
        (stage / "progress.json").write_bytes(r.encoded(progress) + b"\n")
        (stage / "example.json").write_bytes(r.encoded(example(label, start_seed, j.next_seed)) + b"\n")
        manifest = {"schema": 1, "label": label, "data_through": r.iso(boundary), "config": j.config,
                    "expected_comment_utc": r.iso(schedule(label)), "previous_manifest_sha256": prev_sha,
                    "event_interval": [start_receipt, j.events], "seed_interval": [start_seed, j.next_seed],
                    "head_sha256": j.head, "config_sha256": j.config_sha,
                    "file_sha256": {name: e.sha_file(stage / name) for name in FILES},
                    "increment_replayed_cases": regenerated, "increment_replay_cpu_ns": elapsed_cpu,
                    "increment_replay_wall_ns": elapsed_wall, "final_anchor": final}
        (stage / "manifest.json").write_bytes(r.encoded(manifest) + b"\n")
        os.rename(stage, destination)
    return manifest


def verify(root, replay_mode, through=None):
    e.require(through is None or through in LABELS, "unknown endpoint")
    previous = None
    journal = None
    verified = 0
    labels = []
    for label in LABELS:
        path = root / label
        if not path.is_dir():
            e.require(not any((root / later).exists() for later in LABELS[LABELS.index(label)+1:]),
                      "checkpoint missing before later export")
            break
        m = r.read(path / "manifest.json")
        e.require(m["label"] == label and m["previous_manifest_sha256"] == previous, "manifest chain")
        e.require(m["config"]["source_sha256"] == r.sources() and r.digest(m["config"]) == m["config_sha256"],
                  "frozen sources or config")
        if journal is None:
            journal = r.Journal(root, m["config"])
        e.require(journal.config == m["config"], "configuration changed")
        for name in FILES:
            e.require(m["file_sha256"][name] == e.sha_file(path / name), "checkpoint checksum")
        e.require([journal.events, journal.next_seed] == [m["event_interval"][0], m["seed_interval"][0]],
                  "checkpoint continuity")
        batch_in_increment = 0
        for item in members(path):
            if item["kind"] == "benchmark":
                if replay_mode == "full" or (replay_mode == "sample" and batch_in_increment == 0):
                    verified += replay(item)
                batch_in_increment += 1
            journal.absorb(item)
        e.require([journal.events, journal.next_seed, journal.head] == [m["event_interval"][1],
                  m["seed_interval"][1], m["head_sha256"]], "checkpoint endpoint")
        e.require(journal.next_seed-m["seed_interval"][0] == m["increment_replayed_cases"], "increment total")
        boundary = max(cutoff(label), journal.last_wall) if label == FINAL else cutoff(label)
        e.require(m["data_through"] == r.iso(boundary) and m["expected_comment_utc"] == r.iso(schedule(label)),
                  "checkpoint timestamp")
        e.require(r.read(path / "progress.json") == summaries(journal, boundary), "progress recomputation")
        if label == FINAL:
            e.require(m["final_anchor"] == {**journal.summary(boundary), "deadline_utc": r.iso(cutoff(label))},
                      "final anchor")
        else:
            e.require(m["final_anchor"] is None, "unexpected early closure")
        e.require(r.encoded(r.read(path / "example.json")) == r.encoded(example(label, *m["seed_interval"])),
                  "checkpoint example regeneration")
        labels.append(label)
        previous = e.sha_file(path / "manifest.json")
        if through == label:
            break
    e.require(bool(labels) and (through is None or through in labels), "no requested checkpoint")
    return {"through": labels[-1], "checkpoints": len(labels), "originals": journal.next_seed,
            "deletions": e.validated(journal), "events": journal.events, "head": journal.head,
            "last_manifest_sha256": previous, "replayed_in_verification": verified}


def restore(root, data, through):
    result = verify(root, None, through)
    e.require(not data.exists(), "restore destination already exists")
    data.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=data.parent, prefix="restoring-checkpoints-") as temporary:
        stage = Path(temporary) / "journal"
        stage.mkdir()
        (stage / "events").mkdir()
        first = r.read(root / LABELS[0] / "manifest.json")
        r.publish(stage / "config.json", first["config"])
        for label in LABELS:
            for item in members(root / label):
                r.publish(stage / "events" / f"{item['sequence']:08d}.json", item)
            if label == result["through"]:
                break
        journal, _ = r.load(stage)
        e.require(journal.head == result["head"], "restored journal head")
        r.anchors(journal, cutoff(result["through"]), True)
        if result["through"] == FINAL:
            r.close(journal)
        os.rename(stage, data)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    p = parser.add_subparsers(dest="command", required=True)
    for name in ("export", "verify", "restore"):
        cmd = p.add_parser(name)
        cmd.add_argument("--root", required=True, type=Path)
        if name == "export":
            cmd.add_argument("--data", required=True, type=Path)
            cmd.add_argument("--label", choices=LABELS, required=True)
        else:
            cmd.add_argument("--through", choices=LABELS)
            if name == "restore":
                cmd.add_argument("--data", required=True, type=Path)
            else:
                cmd.add_argument("--replay", choices=("sample", "full"))
    args = parser.parse_args()
    if args.command == "export":
        result = export(args.data, args.root, args.label)
    elif args.command == "restore":
        result = restore(args.root, args.data, args.through)
    else:
        result = verify(args.root, args.replay, args.through)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
