"""Verify the frozen reporting inputs, replay both scorings and compare the verdicts."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent
RATERS = ("primary", "repeat")
SCORE_FILES = ("scored.jsonl", "pairs.jsonl", "summary.json", "capture-issues.json",
               "evidence-comparison.json")
VERDICTS = ("formula", "full_question", "clarification_consistent",
            "report_has_open_question", "current_report", "current_targeted_question")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def match_files(left, right):
    if left.read_bytes() != right.read_bytes():
        raise ValueError(f"{left} differs from {right}")


def check_manifest(manifest, root):
    checked = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        expected, name = line.split(maxsplit=1)
        if name in checked or digest(root / name) != expected:
            raise ValueError(f"Invalid checksum or duplicate entry in {manifest.name}: {name}")
        checked.add(name)
    return checked


def check_sources(reg):
    check_manifest(BUNDLE / "REGISTERED.sha256", reg)
    readers = reg / "report-readers"
    source = reg / "report-3pm"
    for manifest, directory in (
        (readers / "ADDENDUM.sha256", readers), (readers / "FROZEN.sha256", readers),
        (readers / "SOURCE.sha256", source), (source / "FROZEN.sha256", source),
        (reg / "report-scorer/SOURCE.sha256", reg / "report-scorer"),
    ):
        check_manifest(manifest, directory)
    match_files(BUNDLE / "evidence.jsonl", reg / "report-current-evidence/evidence.jsonl")
    # The registered SQLite oracle uses assert, so isolate it from PYTHONOPTIMIZE.
    subprocess.run([sys.executable, "-I", "-B", str(source / "check_sql.py")], check=True)


def check_collection(reg):
    receipt = read_json(BUNDLE / "collection.json")
    assignments = read_json(reg / "report-readers/assignment.json")
    total = 0
    for path in sorted((BUNDLE / "returns").glob("*.jsonl")):
        submitted = [row["token"] for row in read_rows(path)]
        assigned = sorted((a for a in assignments if a["reader"] == path.stem),
                          key=lambda a: a["position"])
        packet = read_json(reg / "report-readers/packets" / (path.stem + ".json"))
        if submitted != [a["token"] for a in assigned] or submitted != [q["token"] for q in packet["requests"]]:
            raise ValueError(f"Order or tokens differ for {path.name}")
        if receipt["readers"][path.name] != {"lines": len(submitted), "sha256": digest(path)}:
            raise ValueError(f"Collection receipt differs for {path.name}")
        total += len(submitted)
    if total != receipt["returned"] or total != receipt["assigned"] or total != len(assignments):
        raise ValueError("Collection totals differ")


def replay(reg, work, rater):
    run = work / rater
    shutil.copytree(BUNDLE / "returns", run / "returns")
    shutil.copyfile(BUNDLE / "evidence.jsonl", run / "evidence.jsonl")
    score = [sys.executable, "-I", "-B", str(reg / "report-scorer/score.py")]
    args = ["--registered", str(reg), "--run", str(run)]
    subprocess.run([*score, "lock", *args], check=True)
    match_files(run / "receipts.json", BUNDLE / "receipts.json")
    subprocess.run([*score, "prepare", *args], check=True)
    for name in ("items.jsonl", "JUDGE.md"):
        match_files(run / "blind" / name, BUNDLE / "blind" / name)
    shutil.copyfile(BUNDLE / rater / "judgments.jsonl", run / "judgments.jsonl")
    subprocess.run([*score, "score", *args], check=True)
    for name in SCORE_FILES:
        match_files(run / name, BUNDLE / rater / name)


def compare(work):
    counts = {}
    judgments = {}
    scored = {}
    for rater in RATERS:
        folder = work / rater
        summary = read_json(folder / "summary.json")
        judgments[rater] = {r["id"]: r for r in read_rows(folder / "judgments.jsonl")}
        scored[rater] = {r["blind_id"]: r for r in read_rows(folder / "scored.jsonl")}
        totals = {}
        for arm, arm_scores in summary["arms"].items():
            reports = arm_scores["on_expected_reports"]
            totals[arm] = {
                "primary": arm_scores["primary_success"],
                "interpretation": arm_scores["interpretation_success"],
                "report_primary": reports["primary_success"],
                "both_sites": reports["both_numbers_correct"],
                "clarification_primary": arm_scores["on_expected_clarifications"]["primary_success"],
            }
        counts[rater] = {
            "arms": totals,
            "primary_pairs": summary["pairs"]["primary_success"]["assigned"],
            "warranted_current_only": summary["current_session_evidence"]["underdetermined"]["warranted_current_only_questions"],
        }
    primary, repeat = judgments["primary"], judgments["repeat"]
    if primary.keys() != repeat.keys():
        raise ValueError("The primary and repeat blind IDs differ")
    differences = []
    flagged = []
    changed = Counter()
    for ident in sorted(primary):
        row = scored["primary"][ident]
        other = scored["repeat"][ident]
        info = {"id": ident, "case": row["case"], "arm": row["arm"]}
        fields = {k: [primary[ident][k], repeat[ident][k]]
                  for k in VERDICTS if primary[ident][k] != repeat[ident][k]}
        if fields:
            differences.append({**info, "primary_then_repeat": fields})
        if primary[ident]["dispute"] is not None or repeat[ident]["dispute"] is not None:
            flagged.append({**info, "primary": primary[ident]["dispute"],
                           "repeat": repeat[ident]["dispute"]})
        for endpoint in ("primary_success", "interpretation_success"):
            changed[endpoint] += row[endpoint] != other[endpoint]
    return {
        "blinded_rows": len(primary), "counts": counts, "rows_with_any_verdict_difference": len(differences),
        "differences_by_field": {k: sum(primary[i][k] != repeat[i][k] for i in primary) for k in VERDICTS},
        "verdict_differences": differences, "dispute_notes": flagged,
        "rows_with_different_rationale_text": sum(primary[i]["rationale"] != repeat[i]["rationale"] for i in primary),
        "rows_with_changed_endpoints": dict(changed),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registered", type=Path, default=BUNDLE.parent / "registered")
    reg = parser.parse_args().registered.resolve()
    check_manifest(BUNDLE / "SHA256SUMS", BUNDLE)
    check_sources(reg)
    check_collection(reg)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for rater in RATERS:
            replay(reg, work, rater)
        if compare(work) != read_json(BUNDLE / "sensitivity.json"):
            raise ValueError("Published sensitivity comparison differs from replay")
    print("Verified collection order, receipts, both masked packets, primary and repeat score files, and sensitivity comparison.")


if __name__ == "__main__":
    main()
