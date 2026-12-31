"""Score the frozen words-only reader on its independent collection of wording cases."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from reader import ASK, read

ROOT = Path(__file__).resolve().parent


def load(name):
    return [json.loads(line) for line in (ROOT / name).read_text().splitlines()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for lock in ("READER.sha256", "CASES.sha256"):
        for line in (ROOT / lock).read_text().splitlines():
            wanted, filename = line.split()
            if hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() != wanted:
                raise ValueError(f"Modified locked input {filename}")
    predictions = {}
    for row in load("histories.jsonl"):
        assert all(event["date"] < row["probe"]["date"] for event in row["events"])
        predictions[row["id"]] = read(row["events"], row["probe"])
    totals = defaultdict(Counter)
    pairs = defaultdict(dict)
    results = []
    for gold in load("gold.jsonl"):
        prediction = predictions[gold["id"]]
        results.append({**gold, **prediction})
        for name in ("latest_mention", "word_cues"):
            answer = prediction[name]
            correct = gold["answer"] == answer
            counts = totals[name]
            counts["probes"] += 1
            counts["correct"] += correct
            counts["unsettled"] += gold["answer"] == ASK
            counts["answerable"] += gold["answer"] != ASK
            counts["concrete_on_unsettled"] += gold["answer"] == ASK and answer != ASK
            counts["unnecessary_ask"] += gold["answer"] != ASK and answer == ASK
            counts["wrong_value_on_answerable"] += gold["answer"] != ASK and answer not in (ASK, gold["answer"])
            pair = pairs[name]
            pair[gold["pair"]] = pair.get(gold["pair"], True) and correct
    for name, outcomes in pairs.items():
        totals[name]["pairs_exact"] = sum(outcomes.values())
        totals[name]["pairs"] = len(outcomes)
    outputs = {
        "results.jsonl": "".join(json.dumps(row, sort_keys=True) + "\n" for row in results),
        "summary.json": json.dumps(totals, indent=2, sort_keys=True) + "\n",
    }
    for filename, data in outputs.items():
        path = ROOT / filename
        if args.write:
            path.write_text(data)
        elif path.read_text() != data:
            raise ValueError(f"Retained result differs in {filename}")
    print(outputs["summary.json"], end="")


if __name__ == "__main__":
    main()
