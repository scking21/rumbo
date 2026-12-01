#!/usr/bin/env python3
"""Replay paired reread policies from canonical author choices. Python 3.11+, stdlib."""
import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHOICES = ("A", "B", "ASK")
MISSING = "MISSING"
HANDOFFS = ("ordinary", "authority")
POLICIES = ("handoff_only", "always_full", "on_ask", "on_disagreement")
COSTS = (0, 0.05, 0.1, 0.25)


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_study(path, arms):
    predictions = defaultdict(dict)
    gold = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        row = json.loads(line)
        key = (row["origin"], row["author_id"])
        arm, expected = row["arm"], row["gold"]
        where = f"{path.name} line {number}, {key}, {arm}"
        require(all(isinstance(k, str) and k for k in key), f"Invalid ID in {where}")
        require(arm in arms, f"Unknown arm in {where}")
        require(arm not in predictions[key], f"Duplicate outcome in {where}")
        require(expected in CHOICES, f"Invalid gold in {where}")
        require(gold.setdefault(key, expected) == expected, f"Gold mismatch in {where}")
        prediction = row.get("prediction")
        require(prediction in (*CHOICES, None, "", MISSING), f"Unknown disposition in {where}")
        predictions[key][arm] = prediction or MISSING
    require(bool(gold), f"Empty study at {path}")
    return predictions, gold


def endpoint(prediction, gold):
    if prediction == MISSING:
        return "missing"
    if prediction == gold:
        return "correct"
    if prediction == "ASK":
        return "unnecessary_ask"
    return "action_on_ask" if gold == "ASK" else "wrong_listed_action"


def policy_rows(keys, gold, handoff, native):
    for key in keys:
        full = native[key].get("ordinary", MISSING)
        for index, arm in enumerate(HANDOFFS):
            first = handoff[key].get(arm, MISSING)
            other = handoff[key].get(HANDOFFS[1 - index], MISSING)
            disagree = first in CHOICES and other in CHOICES and first != other
            triggers = (False, True, first == "ASK", disagree)
            for policy, reopen in zip(POLICIES, triggers, strict=True):
                final = full if reopen else first
                correct = final == gold[key]
                initial_correct = first == gold[key]
                yield {
                    "origin": key[0], "author_id": key[1], "handoff": arm, "policy": policy,
                    "gold": gold[key], "initial": first, "other_handoff": other, "ordinary_full": full,
                    "reopened": int(reopen), "final": final, "endpoint": endpoint(final, gold[key]),
                    "helped": int(correct and not initial_correct), "hurt": int(initial_correct and not correct),
                }


def summarize(rows):
    n = len(rows)
    counts = Counter(r["endpoint"] for r in rows)
    reopened = sum(r["reopened"] for r in rows)
    helped = sum(r["helped"] for r in rows)
    hurt = sum(r["hurt"] for r in rows)
    correct = counts["correct"]
    baseline = sum(r["initial"] == r["gold"] for r in rows)
    require(correct == baseline + helped - hurt, "Paired change does not reconcile")
    wrong_action = counts["action_on_ask"] + counts["wrong_listed_action"]
    require(correct + wrong_action + counts["unnecessary_ask"] + counts["missing"] == n,
            "Error types do not partition denominator")
    scores = {}
    for cost in COSTS:
        points = round(correct - cost * reopened, 6)
        scores[str(cost)] = {"points": points, "points_per_case": points / n}
    return {
        "n": n, "reopened": reopened, "correct": correct, "helped": helped, "hurt": hurt,
        "unnecessary_ask": counts["unnecessary_ask"], "unsupported_action": wrong_action,
        "action_on_ask": counts["action_on_ask"], "wrong_listed_action": counts["wrong_listed_action"],
        "missing": counts["missing"], "utility": scores,
    }


def metrics(rows):
    return {arm: {policy: summarize([r for r in rows if r["handoff"] == arm and r["policy"] == policy])
                  for policy in POLICIES} for arm in HANDOFFS}


def key_list(keys):
    return [{"origin": a, "author_id": i} for a, i in sorted(keys)]


def missing(predictions, keys, arms):
    return {arm: key_list(k for k in keys if predictions[k].get(arm, MISSING) == MISSING)
            for arm in arms}


def build(native_path, handoff_path):
    native, native_gold = read_study(native_path, ("ordinary", "evidence"))
    handoff, handoff_gold = read_study(handoff_path, (*HANDOFFS, "menu"))
    native_keys, handoff_keys = set(native), set(handoff)
    keys = sorted(native_keys & handoff_keys)
    require(bool(keys), "No common study IDs")
    for key in keys:
        require(native_gold[key] == handoff_gold[key], f"Cross-study gold mismatch: {key}")
    rows = list(policy_rows(keys, native_gold, handoff, native))
    origins = sorted({r["origin"] for r in rows})
    result = {
        "sha256": {
            "protocol": digest(HERE / "PROTOCOL.md"), "native_normalized": digest(native_path),
            "handoff_normalized": digest(handoff_path),
        },
        "coverage": {
            "native_ids": len(native_keys), "handoff_ids": len(handoff_keys),
            "intersection_count": len(keys), "intersection": key_list(keys),
            "native_only": key_list(native_keys - handoff_keys), "handoff_only": key_list(handoff_keys - native_keys),
            "native_missing_in_intersection": missing(native, keys, ("ordinary",)),
            "handoff_missing_in_intersection": missing(handoff, keys, HANDOFFS),
        },
        "all": metrics(rows),
        "by_origin": {o: metrics([r for r in rows if r["origin"] == o]) for o in origins},
    }
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return {"metrics.json": json.dumps(result, indent=2) + "\n", "rows.tsv": output.getvalue()}


def replay_source_bundles(native_path, handoff_path):
    """Regrade frozen replies in disposable copies and check source task identity."""
    def compare_files(left, right):
        require(left.read_bytes() == right.read_bytes(), f"Source replay differs: {left.name}")

    def indexed(path):
        records = {}
        for line in path.read_text().splitlines():
            row = json.loads(line)
            require(row["id"] not in records, f"Duplicate source ID in {path.name}")
            records[row["id"]] = row
        return records

    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        base = Path(tmp)
        native, handoff = base / "native", base / "handoff"
        shutil.copytree(native_path.parent, native)
        shutil.copytree(handoff_path.parent, handoff)
        env = dict(os.environ, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1")

        def run(folder, script, *args):
            subprocess.run([sys.executable, script, *args], cwd=folder, env=env, check=True,
                           stdout=subprocess.DEVNULL)

        run(native, "replay.py")
        native_scores = base / "full-history-normalized.jsonl"
        run(native, "export_normalized.py", "scored/decisions.jsonl", native_scores)
        compare_files(native_scores, native_path)
        run(handoff, "audit.py")
        for stage in ("stage1", "stage2", "control"):
            require((handoff / stage / "seal.json").is_file(), f"No archived seal for {stage}")
            run(handoff, "seal.py", stage)
        run(handoff, "score.py")
        compare_files(handoff / "normalized.jsonl", handoff_path)
        for author in ("a", "b"):
            for name in ("public.jsonl", "key.jsonl"):
                n = indexed(native / "inputs" / author / name)
                h = indexed(handoff / "inputs" / f"author-{author}.{name}")
                for key in n.keys() & h.keys():
                    require(n[key] == h[key], f"Source {name} differs for {author}/{key}")
    print("Verified source receipts, normalized outcomes, and common transcripts and keys")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=HERE.parent / "native" / "normalized.jsonl")
    parser.add_argument("--handoff", type=Path, default=HERE.parent / "handoff" / "normalized.jsonl")
    parser.add_argument("--write", action="store_true", help="replace archived metrics.json and rows.tsv")
    parser.add_argument("--from-receipts", action="store_true", help="also replay both source study bundles offline")
    args = parser.parse_args()
    if args.from_receipts:
        replay_source_bundles(args.native.resolve(), args.handoff.resolve())
    results = build(args.native, args.handoff)
    for name, content in results.items():
        path = HERE / name
        if args.write:
            path.write_bytes(content.encode())
        else:
            require(path.read_bytes() == content.encode(), f"Replay differs: {name}")
    print(f"{'Wrote' if args.write else 'Verified'} metrics.json and rows.tsv")


if __name__ == "__main__":
    main()
