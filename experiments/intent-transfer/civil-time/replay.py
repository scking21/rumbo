"""Compare checked-in evidence with a deterministic civil-time replay."""
import argparse
import hashlib
import json
import runpy
from collections import Counter
from pathlib import Path

from audit import verify_keys
from policy import read_turn, schedule
from sweep import run_sweep

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
METHODS = ("fixed", "zoned_default", "grounded")
GRADES = ("exact", "wrong_instant", "unwarranted_assumption", "unnecessary_clarification", "wrong_question")


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def grade(actual, expected):
    if actual == expected:
        return "exact"
    commit = actual.startswith("utc ")
    decisive = expected.startswith("utc ")
    if commit:
        return "wrong_instant" if decisive else "unwarranted_assumption"
    return "unnecessary_clarification" if decisive else "wrong_question"


def product_probe():
    source = REPO / "rumbo/scripts/record.py"
    evaluate = runpy.run_path(str(source))["evaluate_check"]
    from datetime import UTC, datetime
    from policy import zone
    ny = zone("America/New_York")
    rows = []
    for first, last, load in [
        ("2025-03-08", "2025-03-09", 480),
        ("2025-07-15", "2025-07-16", 480),
        ("2025-11-01", "2025-11-02", 510),
        ("2025-07-15", "2025-07-16", 510),
    ]:
        check = {"kind": "fits_window", "start": "22:00", "end": "06:00", "end_next_day": True,
                 "segments_min": [load]}
        passed, detail = evaluate(check)
        start = datetime.fromisoformat(first + "T22:00").replace(tzinfo=ny).astimezone(UTC)
        end = datetime.fromisoformat(last + "T06:00").replace(tzinfo=ny).astimezone(UTC)
        elapsed = int((end - start).total_seconds() // 60)
        rows.append({"start_in_new_york": first + "T22:00", "end_in_new_york": last + "T06:00",
                     "elapsed_minutes": elapsed, "elapsed_fits": load <= elapsed,
                     "product_input": check, "product_passed": passed, "product_detail": detail})
    return {"source_sha256": digest(source), "rows": rows}


def run():
    if not __debug__:
        raise RuntimeError("Run Python without -O so the independent checks execute.")
    for s in (ROOT / "freeze.sha256").read_text().splitlines():
        hashed, name = s.split()
        assert digest(ROOT / name) == hashed, name
    examples = []
    public_inputs = {}
    for split in ("development", "holdout"):
        cases = lines(ROOT / f"{split}-cases.jsonl")
        keys = lines(ROOT / f"{split}-key.jsonl")
        assert len({c["id"] for c in cases}) == len(cases)
        for case, key in zip(cases, keys, strict=True):
            assert case["id"] == key["id"]
            assert case["id"] not in public_inputs
            public_inputs[case["id"]] = split
            examples.append((case, key))
    provenance = json.loads((ROOT / "tzdata.json").read_text())
    verified = verify_keys(examples, provenance)
    output, groups = [], {}
    for case, key in examples:
        ident = case["id"]
        split = public_inputs[ident]
        parsed = read_turn(case["turn"])
        expected = key["expected"]
        row = {"id": ident, "split": split, "contrast": key["contrast"], "expected": expected,
               "libc_wall_evidence": verified[ident], "parsed": parsed, "parsed_exact": parsed == key["intent"]}
        summary = groups.setdefault(split, {"cases": 0, "gold_commits": 0, "gold_questions": 0,
                                            "parsed_exact": 0, "tracks": {}})
        summary["cases"] += 1
        summary["gold_commits" if expected.startswith("utc ") else "gold_questions"] += 1
        summary["parsed_exact"] += row["parsed_exact"]
        for track, slots in (("public_text", parsed), ("annotated_timing", key["intent"])):
            methods = {}
            for method in METHODS:
                actual = schedule(case["context"], slots, method)
                score = grade(actual, expected)
                methods[method] = {"output": actual, "grade": score}
                counts = summary["tracks"].setdefault(track, {}).setdefault(method, dict.fromkeys(GRADES, 0))
                counts[score] += 1
            row[track] = methods
        output.append(row)
    for split in groups:
        subset = [row for row in output if row["split"] == split]
        groups[split]["gold_question_types"] = dict(sorted(Counter(
            row["expected"][4:] for row in subset if row["expected"].startswith("ask ")).items()))
    return output, {"splits": groups, "product_window_probe": product_probe()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="save regenerated evidence instead of verifying")
    options = parser.parse_args()
    rows, summary = run()
    encoded = {"trials.jsonl": "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
               "results.json": json.dumps(summary, indent=2, ensure_ascii=False) + "\n"}
    for name, content in encoded.items():
        path = ROOT / name
        if options.write:
            path.write_text(content)
        elif path.read_bytes() != content.encode():
            raise SystemExit(f"evidence mismatch in {name}")
    historical, historical_summary = run_sweep(json.loads((ROOT / "tzdata.json").read_text()))
    for name, payload in (("transition-trials.csv.gz", historical), ("transition-results.json", historical_summary.encode())):
        path = ROOT / name
        if options.write:
            path.write_bytes(payload)
        elif path.read_bytes() != payload:
            raise SystemExit(f"historical evidence mismatch in {name}")
    number = json.loads(historical_summary)["transitions"]
    print(f'{"Wrote" if options.write else "Verified"} {len(rows)} cases, 6 policy/track combinations, '
          f'4 product probes and {number} historical offset changes.')


if __name__ == "__main__":
    main()
