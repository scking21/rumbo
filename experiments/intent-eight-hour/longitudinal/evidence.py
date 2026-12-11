"""Summarize, export and verify the dispatch history study. Standard library, Linux."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import benchmark as b
import runner as r

OUTCOMES = ("correct_assert", "correct_review", "needless_review", "unsupported_assert", "wrong_value")
MODELS = ("latest", "scope_latest", "seen/nearest_relation", "seen/field_nearest",
          "seen/anchored_replay", "unseen/nearest_relation", "unseen/field_nearest", "unseen/anchored_replay")
STRUCTURED = ("nearest_relation", "field_nearest", "anchored_replay")
ALLOWED = re.compile(r"config\.json|final\.json|hour-\d\d\.json|events/\d{8}\.json")
ARTIFACTS = ("receipts.jsonl.gz", "witnesses.json.gz", "RESULTS.md")


def require(test, message):
    if not test:
        raise ValueError(message)


def sha_file(path):
    with path.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def score(counts, key):
    return {name: counts.get(f"{key}/{name}", 0) for name in OUTCOMES}


def wrong(s):
    return s["unsupported_assert"] + s["wrong_value"]


def exact(s):
    return s["correct_assert"] + s["correct_review"]


def rate(n, d):
    return f"{100*n/d:.2f}%" if d else "n/a"


def validated(j):
    c, n = j.counts, j.next_seed
    for model in MODELS:
        overall = score(c, f"overall/{model}")
        require(sum(overall.values()) == n, f"overall outcome conservation: {model}")
        for dimension, members in (("family", b.FAMILIES), ("register", b.STYLES)):
            parts = [score(c, f"{dimension}/{label}/{model}") for label in members]
            require(all(sum(p[o] for p in parts) == overall[o] for o in OUTCOMES),
                    f"stratified conservation: {model}/{dimension}")
    for family_i, family in enumerate(b.FAMILIES):
        for style_i, style in enumerate(b.STYLES):
            residue = family_i + len(b.FAMILIES) * style_i
            expected = len(range(residue, n, len(b.FAMILIES)*len(b.STYLES)))
            require(c.get(f"composition/{family}/{style}", 0) == expected,
                    f"design cell conservation: {family}/{style}")
    for arm in ("seen", "unseen"):
        for baseline in STRUCTURED[:2]:
            pairs = f"paired/{arm}/{baseline}"
            for o in OUTCOMES:
                rows = sum(c.get(f"{pairs}/{o}/{p}", 0) for p in OUTCOMES)
                cols = sum(c.get(f"{pairs}/{p}/{o}", 0) for p in OUTCOMES)
                require(rows == c.get(f"overall/{arm}/{baseline}/{o}", 0), "paired row mismatch")
                require(cols == c.get(f"overall/{arm}/anchored_replay/{o}", 0), "paired column mismatch")
    original_turns = sum(v for k, v in c.items() if k.startswith("act/seen/"))
    require(sum(v for k, v in c.items() if k.startswith("act/unseen/")) == original_turns, "turn count")
    for model in STRUCTURED:
        erasures = sum(v for k, v in c.items() if k.startswith(f"erasure/{model}/"))
        require(erasures == original_turns == sum(score(c, f"erased_outcome/{model}").values()),
                "erasure conservation")
    return original_turns


def erasures(c, model, required, flipped=None, joint=None):
    return sum(c.get(f"erasure/{model}/{required}/{flip}/{exactness}", 0)
               for flip in ((flipped,) if flipped else ("flip", "stable"))
               for exactness in ((joint,) if joint else ("both_exact", "inexact")))


def verified_final(directory, replay=None):
    j, replayed = r.load(directory, replay=replay)
    last = j.config["deadline_ns"]
    require((directory / "final.json").exists(), "journal is not closed")
    r.anchors(j, last, False, require_all=True)
    summary = j.summary(max(last, j.last_wall))
    summary["deadline_utc"] = r.iso(last)
    require(summary == r.read(directory / "final.json"), "closed anchor mismatch")
    validated(j)
    return j, replayed, summary


def atomic_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".writing-", delete=False) as out:
        tmp = Path(out.name)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def archive(data, path):
    entries = ["config.json", *(p.name for p in sorted(data.glob("hour-*.json"))), "final.json"]
    entries.extend(p.relative_to(data).as_posix() for p in sorted((data / "events").glob("*.json")))
    with path.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as out:
        for name in entries:
            row = {"name": name, "value": r.read(data / name)}
            out.write(r.encoded(row) + b"\n")


def unpack(source, dest):
    dest.mkdir(parents=True, exist_ok=True)
    require(not any(dest.iterdir()), "unpack destination must be empty")
    (dest / "events").mkdir()
    names = set()
    with gzip.open(source, "rt") as inp:
        for line in inp:
            row = json.loads(line)
            name = row["name"]
            require(ALLOWED.fullmatch(name) and name not in names, "invalid journal member")
            names.add(name)
            (dest / name).write_bytes(r.encoded(row["value"]) + b"\n")


def witnesses(n):
    # First stored batch samples all share a design cell when batch size is divisible by forty.
    # This stratified selection depends only on cell identity and the final seed count.
    rows = []
    for fi, family in enumerate(b.FAMILIES):
        for si, style in enumerate(b.STYLES):
            idx = fi + len(b.FAMILIES) * si
            options = range(idx, n, len(b.FAMILIES)*len(b.STYLES))
            if options:
                key = f"dispatch-witness-v1/{family}/{style}".encode()
                seed = options[int.from_bytes(hashlib.sha256(key).digest(), "big") % len(options)]
                raw, _ = b.trial(seed)
                rows.append(raw)
    return sorted(rows, key=lambda row: row["seed"])


def reporting(j, summary):
    c, n = j.counts, j.next_seed
    turn_count = validated(j)
    lines = ["# Dispatch history comparison", "",
             f"The study scored {n:,} fresh synthetic conversations and {turn_count:,} single-turn deletions. "
             f"Each conversation asks for a complete worker, site and day on one ticket. The "
             "generator uses ten scenario families, four wording registers and 72 speech-act phrasings.",
             "", "## Original histories", "",
             "| Model | Correct assertion | Correct review | Needless review | Unsupported assertion | Wrong tuple | Exact |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for model in MODELS:
        s = score(c, "overall/" + model)
        lines.append("| " + " | ".join([model, *(f"{s[o]:,}" for o in OUTCOMES), rate(exact(s), n)]) + " |")
    lines += ["", "The seen control trains on each register's own phrasings. The unseen arm withholds "
              "all phrasings from the evaluation register. Wrong assertions include unsupported assertions and wrong tuples.",
              "", "## Paired comparisons on unseen wording", "",
              "| Compared with anchored replay | Wrong assertions removed | Wrong assertions introduced | Needless reviews removed | Needless reviews introduced |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for base in STRUCTURED[:2]:
        pairs = f"paired/unseen/{base}"
        movements = []
        for bad in (("wrong_value", "unsupported_assert"), ("needless_review",)):
            removed = sum(c.get(f"{pairs}/{i}/{k}", 0) for i in bad for k in OUTCOMES if k not in bad)
            added = sum(c.get(f"{pairs}/{i}/{k}", 0) for i in OUTCOMES for k in bad if i not in bad)
            movements.extend([removed, added])
        lines.append(f"| {base} | " + " | ".join(f"{i:,}" for i in movements) + " |")
    lines += ["", "Each cell counts original histories crossing the named error boundary when the comparator is replaced by anchored replay.",
              "", "## Transfer across registers and scenarios", "",
              "| Held-out register or scenario | Histories | Anchored exact | Anchored wrong assertions | Anchored needless reviews | Nearest-relation wrong assertions | Nearest-relation needless reviews | Field-nearest wrong assertions | Field-nearest needless reviews |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for dim, members in (("register", b.STYLES), ("family", b.FAMILIES)):
        for label in members:
            prefix = f"{dim}/{label}/unseen"
            nearest, field, anchor = (score(c, f"{prefix}/{m}") for m in STRUCTURED)
            total = sum(anchor.values())
            lines.append("| " + " | ".join([label, f"{total:,}", rate(exact(anchor), total),
                                           rate(wrong(anchor), total), rate(anchor["needless_review"], total),
                                           rate(wrong(nearest), total), rate(nearest["needless_review"], total),
                                           rate(wrong(field), total), rate(field["needless_review"], total)]) + " |")
    lines += ["", "The first four rows withhold a wording register when fitting the speech-act classifier. The following ten rows break down the same predictions by construction scenario. Templates, vocabulary and world rules come from one authoring process.",
              "", "## Single-turn deletions under unseen wording", "",
              "| Model | Gold changed | Prediction changed given gold change | Both exact given gold change | Gold stable | Prediction changed given stable gold |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for model in STRUCTURED:
        changed, stable = erasures(c, model, "gold_change"), erasures(c, model, "gold_stable")
        lines.append(f"| {model} | {changed:,} | {rate(erasures(c, model, 'gold_change', 'flip'), changed)} | "
                     f"{rate(erasures(c, model, 'gold_change', joint='both_exact'), changed)} | {stable:,} | "
                     f"{rate(erasures(c, model, 'gold_stable', 'flip'), stable)} |")
    lines += ["", "Every original yields one deletion per turn. Deletions within an original are correlated. A changed prediction can still be wrong, so the joint exact column requires both the original and the deleted history to match gold.",
              "", "## Time and provenance", "",
              "| Recorded measure | Seconds |", "| --- | ---: |"]
    for key in ("benchmark_cpu_ns", "benchmark_wall_ns", "idle_wall_ns", "idle_cpu_ns", "discarded_wall_ns",
                "discarded_cpu_ns", "unobserved_before_last_ns", "unobserved_after_last_ns"):
        lines.append(f"| {key.removesuffix('_ns').replace('_', ' ')} | {summary[key]/1e9:,.3f} |")
    lines += ["", f"The closed journal contains {j.batches:,} accepted batches and the contiguous seed range "
              f"[0, {n:,}). Its head SHA-256 is `{j.head}`. The journal records each hourly prefix and its final deadline. "
              "Batch CPU excludes intentional pacing, setup, external verification and publication.",
              "", "The archived witnesses contain one seed per populated scenario/register cell, selected without inspecting "
              "outcomes. The larger corpus repeats the same design families. These comparisons measure behavior under the "
              "dispatch rules and wording in the protocol. They do not establish real-user error rates or evaluate a deployed Rumbo predictor.",
              "", "To regenerate every archived prediction and validate the totals, run the following from the longitudinal directory.",
              "", "```sh", "python3 -B evidence.py verify --out checkpoints/1750/final --replay full", "```", ""]
    return "\n".join(lines).encode()


def package(data, output):
    j, _, summary = verified_final(data)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix=".packing-") as temp:
        staging = Path(temp)
        archive(data, staging / ARTIFACTS[0])
        (staging / ARTIFACTS[1]).write_bytes(gzip.compress(r.encoded(witnesses(j.next_seed)) + b"\n", mtime=0))
        (staging / ARTIFACTS[2]).write_bytes(reporting(j, summary))
        with tempfile.TemporaryDirectory() as extracted:
            destination = Path(extracted)
            unpack(staging / ARTIFACTS[0], destination)
            started = r.stamp()
            restored, replayed, final = verified_final(destination, "full")
            ended = r.stamp()
        require(restored.head == j.head and replayed == j.next_seed and final == summary, "roundtrip replay")
        audit = {"schema": 1, "final": summary, "originals": j.next_seed,
                 "single_turn_deletions": validated(j), "witnesses": min(j.next_seed, len(b.FAMILIES)*len(b.STYLES)),
                 "closed_archive_replayed_cases": replayed, "verification_cpu_ns": ended[2]-started[2],
                 "verification_wall_ns": ended[1]-started[1], "verified_at_utc": r.iso(ended[0]),
                 "artifact_sha256": {name: sha_file(staging / name) for name in ARTIFACTS},
                 "sources": j.config["source_sha256"], "verification_source_sha256": sha_file(Path(__file__))}
        for name in ARTIFACTS:
            os.replace(staging / name, output / name)
        atomic_bytes(output / "AUDIT.json", r.encoded(audit) + b"\n")
    return audit


def verify(output, replay):
    audit = r.read(output / "AUDIT.json")
    require(sha_file(Path(__file__)) == audit["verification_source_sha256"], "verification source changed")
    for name in ARTIFACTS:
        require(sha_file(output/name) == audit["artifact_sha256"][name], "publication checksum: " + name)
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        unpack(output / ARTIFACTS[0], directory)
        j, replayed, summary = verified_final(directory, replay)
        require(summary == audit["final"] and j.next_seed == audit["closed_archive_replayed_cases"],
                "publication anchor")
        require(audit["single_turn_deletions"] == validated(j), "publication erasure count")
        require((output / ARTIFACTS[2]).read_bytes() == reporting(j, summary), "published report changed")
        require(gzip.decompress((output / ARTIFACTS[1]).read_bytes()) == r.encoded(witnesses(j.next_seed))+b"\n",
                "stratified witness replay")
    return {"seeds": j.next_seed, "head": j.head, "replayed_cases": replayed, "deletions": validated(j)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name in ("package", "verify", "unpack"):
        p = subs.add_parser(name)
        if name != "verify":
            p.add_argument("--data", required=True, type=Path)
        p.add_argument("--out", required=True, type=Path)
        if name == "verify":
            p.add_argument("--replay", choices=("sample", "full"))
    a = parser.parse_args()
    if a.command == "package":
        result = package(a.data, a.out)
    elif a.command == "verify":
        result = verify(a.out, a.replay)
    elif a.command == "unpack":
        unpack(a.out / ARTIFACTS[0], a.data)
        result = {"directory": str(a.data)}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
