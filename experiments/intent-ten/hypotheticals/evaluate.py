"""Recompute the two splits and compare methods on exactly the same dialogues."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from predict import NONE, UNKNOWN, mentions

ROOT = Path(__file__).resolve().parent
ARMS = ("latest", "filter", "last_proposal", "frames")
SPECIAL = {NONE, UNKNOWN}


def verify(name):
    for entry in (ROOT / name).read_text().splitlines():
        digest, filename = entry.split()
        actual = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
        if digest != actual:
            raise ValueError(f"Hash mismatch for {filename}")


def load_rows(filename):
    rows = [json.loads(line) for line in (ROOT / filename).read_text().splitlines()]
    by_id = {row["id"]: row for row in rows}
    assert len(rows) == len(by_id)
    return by_id


def pair_rows(rows):
    pairs = defaultdict(list)
    for row in rows:
        if row["pair"]:
            pairs[row["pair"]].append(row)
    return pairs.values()


def validate_pairs(cases, rows):
    for paired in pair_rows(rows):
        assert len(paired) == 2
        a, b = (cases[item["id"]]["input"] for item in paired)
        assert a["catalog"] == b["catalog"] and a["record"] == b["record"]
        assert len(a["user_turns"]) == len(b["user_turns"])
        assert sum(x != y for x, y in zip(a["user_turns"], b["user_turns"])) == 1
        for x, y in zip(a["user_turns"], b["user_turns"]):
            assert mentions(x, a["catalog"]) == mentions(y, b["catalog"])


def is_correct(row, arm):
    return row["predictions"][arm] == row["gold"]


def scores(rows, arm):
    counts = Counter()
    for row in rows:
        pred, gold = row["predictions"][arm], row["gold"]
        if pred == gold:
            counts["exact"] += 1
            counts["correct_" + (gold if gold in SPECIAL else "choice")] += 1
        elif pred in SPECIAL and gold not in SPECIAL:
            counts["missed_choice"] += 1
        elif pred not in SPECIAL:
            counts["wrong_concrete"] += 1
            if gold in SPECIAL:
                counts["invented_on_open"] += 1
        else:
            counts["confused_open_states"] += 1
    measures = ("exact", "correct_choice", "correct_NONE", "correct_UNRESOLVED",
                "missed_choice", "wrong_concrete", "invented_on_open", "confused_open_states")
    return {metric: counts[metric] for metric in measures}


def summarize(rows):
    comparisons = {}
    for i, stronger in enumerate(ARMS):
        for weaker in ARMS[:i]:
            combinations = Counter((is_correct(row, stronger), is_correct(row, weaker)) for row in rows)
            comparisons[f"{stronger}_vs_{weaker}"] = {
                "gains": combinations[True, False], "losses": combinations[False, True],
                "both_right": combinations[True, True], "both_wrong": combinations[False, False],
            }
    result = {
        "n": len(rows), "gold": dict(Counter(row["gold"] if row["gold"] in SPECIAL else "choice" for row in rows)),
        "arms": {arm: scores(rows, arm) for arm in ARMS}, "matched": comparisons,
    }
    pairs = list(pair_rows(rows))
    if pairs:
        report = {}
        for flip in (True, False):
            subset = [p for p in pairs if (p[0]["gold"] != p[1]["gold"]) == flip]
            report["flip" if flip else "invariant"] = {
                "n": len(subset),
                "both_exact": {arm: sum(all(is_correct(row, arm) for row in p) for p in subset) for arm in ARMS},
                "predictions_differ": {
                    arm: sum(p[0]["predictions"][arm] != p[1]["predictions"][arm] for p in subset) for arm in ARMS
                },
            }
        result["pairs"] = report
    return result


def run():
    verify("METHOD.sha256")
    verify("CASES.sha256")
    cases = load_rows("cases.jsonl")
    # The executable sees one payload at a time over stdin. It does not import this scorer.
    outputs = {}
    for case_id, row in cases.items():
        obs = row["input"]
        assert set(obs) == {"user_turns", "catalog", "record"}
        proc = subprocess.run([sys.executable, "-I", str(ROOT / "predict.py")], input=json.dumps(obs),
                              capture_output=True, text=True, check=True)
        preds = json.loads(proc.stdout)
        assert set(preds) == set(ARMS) and set(preds.values()) <= set(obs["catalog"]) | SPECIAL
        outputs[case_id] = preds
    keys = load_rows("key.jsonl")
    assert set(keys) == set(outputs)
    validate_pairs(cases, keys.values())
    rows = [{**meta, "predictions": outputs[case_id]} for case_id, meta in keys.items()]
    return {"summary": {
        split: summarize([row for row in rows if row["split"] == split]) for split in ("controlled", "transfer")
    }, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    output = json.dumps(run(), indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(output)
    else:
        sys.stdout.write(output)
