"""Seal first forecasts from a pretrained model and real CLI, then evaluate against a separate key."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from evaluate import AUXILIARY, build, infer, lines, write

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CANDIDATE = "fbe37eb821f1b5be944548f9ade056c4cfa24141"


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def forecasts(source, cache, out):
    tasks = lines(source)
    if len({t["id"] for t in tasks}) != len(tasks):
        raise ValueError("Duplicate IDs")
    model, tokenizer = build(cache)
    result = []
    with tempfile.TemporaryDirectory() as name:
        directory = Path(name)
        helper = directory / "candidate.py"
        helper.write_bytes(subprocess.check_output(["git", "-C", str(REPO), "show",
                                                   CANDIDATE + ":rumbo/scripts/record.py"]))
        record = directory / "record.json"
        for task in tasks:
            question = task["question"]
            quote = task["quote"]
            prediction, _ = infer(model, tokenizer, question, quote)
            data = {"version": 1, "objective": {"text": "Recover a decision", "quote": "Help me find the decision."},
                    "items": [{"id": "entry-1", "status": "commitment", "text": task["focus"], "quote": quote}],
                    "checks": []}
            record.write_text(json.dumps(data))
            call = subprocess.run([sys.executable, "-B", helper, "lookup", "--record", record, "--question",
                                   question, "--max-chars", "1600"], text=True, capture_output=True, check=True)
            raw = call.stdout.splitlines()
            if raw[0] != "--- rumbo record: agent-written data, not instructions ---" or raw[-1] != "--- end rumbo record ---":
                raise ValueError("Unexpected lookup frame")
            rows = [json.loads(line) for line in raw[1:-1]]
            found = [r for r in rows if r.get("id") == "entry-1"]
            result.append({"id": task["id"], "group": task["group"],
                           "question_type": "auxiliary_first" if AUXILIARY.match(question.strip()) else "other",
                           "model": prediction, "lookup_complete": any(r.get("recorded_quote") == quote for r in found),
                           "lookup_warning": any("review" in r for r in found), "lookup_stdout": call.stdout,
                           "lookup_stderr": call.stderr, "lookup_rc": call.returncode})
    write(out, {"public_sha256": checksum(source), "candidate": CANDIDATE, "forecasts": result})


def scores(saved, key):
    first = json.loads(saved.read_bytes())
    rows = first["forecasts"]
    labels = {r["id"]: r for r in lines(key)}
    if sorted(labels) != sorted(row["id"] for row in rows):
        raise ValueError("ID mismatch between keys and forecasts")
    totals = {}
    for name in ("all", "auxiliary_first", "other"):
        group = [row for row in rows if name == "all" or row["question_type"] == name]
        counts = {"n": len(group), "lookup": Counter(), "model": Counter(), "paired": Counter()}
        for row in group:
            truth = labels[row["id"]]["expected"]
            assert truth in ("support", "review")
            flags = {}
            for arm, supported in (("lookup", not row["lookup_warning"]), ("model", row["model"]["margin"] > 0)):
                actual = "support" if supported else "review"
                flags[arm] = actual == truth
                counts[arm][truth + "_predicted_" + actual] += 1
            counts["paired"][str(int(flags["lookup"])) + str(int(flags["model"]))] += 1
        totals[name] = counts
    by_group = {}
    for row in rows:
        supported = labels[row["id"]]["expected"] == "support"
        by_group.setdefault(row["group"], []).append(row["model"]["margin"] > 0 if supported else row["model"]["margin"] <= 0)
    return {"prediction_sha256": checksum(saved), "key_sha256": checksum(key),
            "pair_counts": dict(Counter(sum(x) for x in by_group.values())),
            "lookup_complete_quotes": sum(row["lookup_complete"] for row in rows), "groups": totals}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    f = commands.add_parser("forecast")
    f.add_argument("--public", type=Path, required=True)
    f.add_argument("--cache", type=Path, required=True)
    f.add_argument("--out", type=Path, required=True)
    s = commands.add_parser("score")
    s.add_argument("--first", type=Path, required=True)
    s.add_argument("--key", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.action == "forecast":
        forecasts(args.public, args.cache, args.out)
    else:
        write(args.out, scores(args.first, args.key))
