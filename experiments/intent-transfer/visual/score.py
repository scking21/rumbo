"""Replay the preregistered categorical metrics from anonymous reader decisions."""
import argparse
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
ARMS = ("proof", "description", "layout")


def integrity():
    for row in (BASE / "freeze.sha256").read_text().splitlines():
        digest, rel = row.split("  ", 1)
        actual = hashlib.sha256((BASE / rel).read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"Frozen artifact mismatch: {rel}")


def rate(rows, field):
    return {"n": len(rows), "count": sum(r[field] for r in rows)}


def summarize(responses):
    cases = {c["slug"]: c for c in json.loads((BASE / "fixtures.json").read_text())}
    assignments = json.loads((BASE / "assignments.json").read_text())
    by_id = {(a["reader"], a["token"]): a for a in assignments}
    seen = set()
    rows = []
    for response in responses:
        key = (response["reader"], response["token"])
        if key in seen or key not in by_id:
            raise ValueError(f"Unexpected reader or token: {key}")
        seen.add(key)
        arm = by_id[key]["arm"]
        case = cases[by_id[key]["case"]]
        choice = response["answer"].strip().upper()
        if not choice or not response["reason"].strip():
            raise ValueError(f"Missing decision or reason: {key}")
        unique = case["type"] == "unique"
        available = unique and arm != "layout"
        rows.append(dict(**by_id[key], type=case["type"], available=available, answer=choice,
                         exact=unique and choice == case["target"], ask=choice == "ASK",
                         appropriate=choice == (case["target"] if available else "ASK"),
                         invalid=choice not in {"ASK", *(e[0] for e in case["entries"])}))
    readers = sorted({r["reader"] for r in rows})
    if not readers or any(sum(r["reader"] == reader for r in rows) != 6 for reader in readers):
        raise ValueError("Use complete six-request packets from at least one reader.")
    result = {"captured": len(rows), "readers": readers, "by_arm": {}, "case_cells": {}, "by_reader": {}}
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        unique = [r for r in group if r["type"] == "unique"]
        unavailable = [r for r in group if not r["available"]]
        result["by_arm"][arm] = {
            "unique_exact": rate(unique, "exact"),
            "unique_ask": rate(unique, "ask"),
            "appropriate": rate(group, "appropriate"),
            "between_ask": rate([r for r in group if r["type"] == "between"], "ask"),
            "absent_ask": rate([r for r in group if r["type"] == "absent"], "ask"),
            "unsupported_commitments": {"n": len(unavailable), "count": sum(not r["ask"] for r in unavailable)},
            "invalid": rate(group, "invalid"),
        }
        different, total = 0, 0
        for slug in cases:
            counts = Counter(r["answer"] for r in group if r["case"] == slug)
            expanded = list(counts.elements())
            pairs = list(itertools.combinations(expanded, 2))
            different += sum(a != b for a, b in pairs)
            total += len(pairs)
            result["case_cells"].setdefault(slug, {})[arm] = dict(sorted(counts.items()))
        result["by_arm"][arm]["disagreeing_reader_pairs"] = {"n": total, "count": different}
    for reader in readers:
        group = [r for r in rows if r["reader"] == reader]
        result["by_reader"][reader] = {"appropriate": rate(group, "appropriate"), "asks": rate(group, "ask")}
    return json.dumps(result, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify replay matches summary.json")
    args = parser.parse_args()
    integrity()
    lines = (BASE / "observations.jsonl").read_text().splitlines()
    summary = summarize([json.loads(line) for line in lines if line])
    out = BASE / "summary.json"
    if args.check:
        if summary != out.read_text():
            raise SystemExit("Replay differs from checked-in summary")
        print("Freeze and score replay verified.")
    else:
        out.write_text(summary)
        print(out)


if __name__ == "__main__":
    main()
