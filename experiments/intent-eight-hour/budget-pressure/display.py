"""Verify the archived row stream and count quotes, visible item pointers and omissions."""
from collections import Counter, defaultdict
import argparse
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def classify(rows, target, quote):
    pointers = [row["--item"] for row in rows if "--item" in row]
    full = [row for row in rows if row.get("id") == target]
    if len(full) > 1 or pointers.count(target) > 1 or (full and target in pointers):
        raise ValueError("Target appeared more than once in one lookup")
    if full:
        kind = "whole_quote" if full[0].get("recorded_quote") == quote else "other_content"
    elif target in pointers:
        kind = "target_pointer"
    else:
        kind = "target_absent"
    return kind, bool(pointers and pointers[0] == target)


def summarize(root, through):
    questions = [json.loads(line) for line in (HERE / "questions.jsonl").read_bytes().splitlines()]
    quotes = {row["id"]: row["record_quote"] for row in questions}
    arms = {name: defaultdict(Counter) for name in ("base", "candidate")}
    count = 0
    chain = None
    different = 0
    for manifest in sorted(root.glob("*/snapshot.json")):
        if manifest.parent.name > through:
            continue
        m = json.loads(manifest.read_bytes())
        if chain is None:
            chain = digest(encoded(m["config"]))
        packed = (manifest.parent / "pairs.jsonl.gz").read_bytes()
        if chain != m["start_chain"] or count != m["first"] or digest(packed) != m["sha256"]:
            raise ValueError(f"Invalid starting point or archive for {manifest}")
        for line in gzip.decompress(packed).splitlines():
            row = json.loads(line)
            data = row["payload"]
            chain = digest(chain.encode() + encoded(data))
            if row["i"] != count or row["chain"] != chain:
                raise ValueError(f"Unexpected entry at {count}")
            count += 1
            task_id, *_, budget = data["cell"]
            observations = []
            for arm, totals in arms.items():
                source = data[arm]
                if source["rc"] or "unparsed" in source:
                    observed = ("unreadable_return", False)
                else:
                    observed = classify(source["rows"], "entry-1", quotes[task_id])
                kind, first = observed
                totals[budget][kind] += 1
                if first:
                    totals[budget]["first_visible_pointer_is_target"] += 1
                observations.append(observed)
            different += int(observations[0] != observations[1])
        if count != m["stop"] or chain != m["end_chain"]:
            raise ValueError(f"Unexpected end for {manifest}")
    if not (root / through / "snapshot.json").is_file():
        raise ValueError("Requested checkpoint is missing")
    return {"through_checkpoint": through, "complete_pairs": count, "end_chain": chain,
            "display_disagreements": different, "by_arm_and_budget": arms}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkpoints", type=Path, default=HERE / "checkpoints")
    p.add_argument("--through", required=True)
    args = p.parse_args()
    print(json.dumps(summarize(args.checkpoints, args.through), sort_keys=True, indent=2))
