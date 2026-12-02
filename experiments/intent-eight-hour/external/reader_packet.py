"""Reconstruct private blinded requests, or check and normalize the first reader return."""

import argparse
import json
from pathlib import Path

from sources import get_splits, opaque, write_json


def convert(cache, out, answers):
    _, _, test, _ = get_splits(cache)
    topics = {opaque(t["id"]): t for t in test}
    if not answers:
        write_json(out, [{"id": code, "request": topics[code]["request"]} for code in sorted(topics)])
        return
    reader = json.loads(answers.read_text())
    by_code = {r["id"]: r for r in reader}
    if len(reader) != len(by_code) or set(by_code) != set(topics):
        raise ValueError("Reader packet has duplicate, missing or unknown IDs")
    rows = []
    for code, topic in topics.items():
        row = by_code[code]
        pct = row["pct"]
        if len(pct) != 4 or not all(type(v) is int and 0 <= v <= 100 for v in pct) or sum(pct) != 100:
            raise ValueError(f"Invalid probabilities for {code}")
        if type(row["score"]) is not int or row["score"] not in (1, 2, 3, 4):
            raise ValueError(f"Invalid ordinal score for {code}")
        rows.append({"topic_id": topic["id"], "score": row["score"], "pct": pct})
    write_json(out, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--answers", type=Path)
    args = parser.parse_args()
    convert(args.cache, args.out, args.answers)
