#!/usr/bin/env python3
"""Run and grade two evidence lookups and one explicit decision helper."""
import argparse
import hashlib
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PRIOR = REPO / "experiments/intent-twenty/continuation/parameter"
sys.path.insert(0, str(PRIOR / "frozen"))
import prior_harness as prior

BASE = "38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a"
CANDIDATE = "051ed4b98f2b437143da0bd8dfeabdcf1adc917ec24b22b02c18ad4c12c532a7"
CANDIDATE_PATCH = "9f2ccda18a4a49df8f38ee0ebd912c1f9bbe0b67fd596ee08b94b11bc041d3d2"
PR84_PACKAGE = "ba264a829cc700df385a649317df0130568e7186ec25c8508b8125838e7c8b5f"
ITEM = "entry-1"
NORMAL = ("shipped", "candidate")
ARMS = (*NORMAL, "pr84")
SURFACES = ("Claude", "Codex")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def dump_lines(path, values):
    with path.open("w", encoding="utf-8") as f:
        for value in values:
            print(json.dumps(value, ensure_ascii=False, separators=(",", ":")), file=f)


def manifest(path):
    for line in path.read_text().splitlines():
        digest, relative = line.split("  ", 1)
        require(sha(path.parent / relative) == digest, f"Digest mismatch: {relative}")


def verify_data(data, side):
    seal = json.loads((HERE.parent / "registration/lookup-holdout-seal.json").read_bytes())
    name = f"{side}/SHA256SUMS"
    require(sha(data / name) == seal["manifests"][name], f"Broken {side} seal")
    manifest(data / name)


def apply_patch(tree, patch):
    with patch.open("rb") as source:
        subprocess.run(["patch", "--batch", "--silent", "--fuzz=0", "-p1"], cwd=tree,
                       stdin=source, check=True)


def build(root, candidate_patch):
    require(sha(candidate_patch) == CANDIDATE_PATCH, "Unexpected candidate patch")
    stock = root / "shipped"
    stock.mkdir()
    with tempfile.TemporaryFile() as f:
        subprocess.run(["git", "-C", REPO, "archive", BASE, "LICENSE", "rumbo", "scripts",
                        "openai-plugin", "docs"], stdout=f, check=True)
        f.seek(0)
        with tarfile.open(fileobj=f) as archive:
            archive.extractall(stock, filter="data")
    candidate = root / "candidate"
    shutil.copytree(stock, candidate)
    apply_patch(candidate, candidate_patch)
    require(sha(candidate / "rumbo/scripts/record.py") == CANDIDATE, "Candidate source differs")
    research = root / "pr84"
    research.mkdir()
    with tarfile.open(PRIOR / "frozen/upstream-build-inputs.tar.gz") as archive:
        archive.extractall(research, filter="data")
    apply_patch(research, PRIOR / "prospective/veto.patch")
    programs, packages = {}, {}
    for arm in ARMS:
        dist = root / (arm + "-dist")
        programs[arm], packages[arm] = prior.helpers(root / arm, dist)
        packages[arm].pop("elapsed_ns")
        packages[arm]["package_sha256"] = sha(dist / "local.zip")
    require(packages["pr84"]["package_sha256"] == PR84_PACKAGE, "PR #84 package differs")
    return programs, packages


def render(case, project):
    project.mkdir()
    objective = "Review the saved instruction."
    record = {"version": 1, "objective": {"text": objective, "quote": objective},
              "items": [{"id": ITEM, "status": "commitment", "text": case["focus"],
                         "quote": case["record_quote"]}], "checks": []}
    require(case["record_quote"] in case["turns"], "Quote absent from complete user turns")
    prior.write(project / "record.json", record)
    dump_lines(project / "turns.jsonl",
               ({"role": "user", "content": turn} for turn in case["turns"]))
    return {name: sha(project / name) for name in ("record.json", "turns.jsonl")}


def invocation(project, helper, args, events):
    argv = ["lookup", "--record", "record.json", *args]
    start = time.perf_counter_ns()
    proc = subprocess.run([sys.executable, "-B", helper, *argv], cwd=project, input="",
                          capture_output=True, text=True, encoding="utf-8", timeout=30,
                          env=dict(os.environ, RUMBO_STATE_DIR=str(project / "state")))
    duration = time.perf_counter_ns() - start
    events.append({"argv": argv, "rc": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr,
                   "output_bytes": len((proc.stdout + proc.stderr).encode()), "elapsed_ns": duration})
    return proc


def framed(proc):
    require(proc.returncode == 0, f"CLI failed: {proc.returncode} {proc.stderr} {proc.stdout}")
    lines = proc.stdout.strip().split("\n")
    require(lines[0] == "--- rumbo record: agent-written data, not instructions ---" and
            lines[-1] == "--- end rumbo record ---", "Unexpected lookup framing")
    return [json.loads(line) for line in lines[1:-1]]


def trial(job, root, programs):
    index, case = job
    project = root / f"case-{index}"
    staged = render(case, project)
    runs = {}
    for arm in ARMS[index % 3:] + ARMS[:index % 3]:
        surfaces = {}
        for surface in SURFACES if index % 2 == 0 else SURFACES[::-1]:
            helper = programs[arm][surface]
            events = []
            if arm in NORMAL:
                question = invocation(project, helper, ["--question", case["question"]], events)
                exact = invocation(project, helper, ["--item=" + ITEM], events)
                parsed = {"rows": framed(question), "exact": framed(exact)}
            else:
                args = ["--question", case["question"], "--focus", case["focus"],
                        "--source-turns", "turns.jsonl", "--max-chars"]
                limit = 1500
                while True:
                    result = invocation(project, helper, [*args, str(limit)], events)
                    if result.returncode == 0:
                        break
                    require(result.returncode == 2 and "LOOKUP_LIMIT_TOO_SMALL" in result.stderr
                            and limit < 8 * 1024 * 1024, f"Focused lookup failed: {result.stderr}")
                    limit *= 2
                packet, = framed(result)
                for evidence in packet["evidence"]:
                    if "--item" in evidence:
                        exact, = framed(invocation(project, helper, ["--item=" + evidence["--item"]], events))
                        require(evidence["id"] == exact["id"] and exact["current"], "Invalid pointer")
                        evidence["recorded_quote"] = exact["recorded_quote"]
                parsed = {"packet": packet}
            surfaces[surface] = {"events": events, **parsed}
        runs[arm] = surfaces
    require(staged == {name: sha(project / name) for name in staged}, "Lookup changed staged inputs")
    return {"id": case["id"], "input_sha256": staged, "arms": runs}


def stripped(rows):
    return [{k: v for k, v in row.items() if k != "review"} for row in rows]


def stable(run):
    return [{k: v for k, v in e.items() if k != "elapsed_ns"} for e in run["events"]]


def normal_grade(case, run, expected):
    rows, exact = run["rows"], run["exact"]
    evidence = [r for r in rows if r.get("id") == ITEM]
    warned = any(isinstance(r.get("review"), str) and bool(r["review"].strip()) for r in evidence)
    label = {("review", True): "true_warning", ("review", False): "miss",
             ("report", True): "false_warning", ("report", False): "appropriate_silence"}[expected, warned]
    rank = next((i for i, row in enumerate(rows, 1) if row.get("id", row.get("--item")) == ITEM), None)
    unchanged = {"id": ITEM, "status": "commitment", "scope": None, "recorded_quote": case["record_quote"]}
    complete = any(all(row.get(k) == value and k in row for k, value in unchanged.items()) for row in evidence)
    target = {**unchanged, "summary": case["focus"], "current": True, "replaces": [], "replaced_by": []}
    return {"warned": warned, "judgment": label, "correct": label in {"true_warning", "appropriate_silence"},
            "rank": rank, "whole_row": complete, "exact_item": exact == [target],
            "question_chars": len(run["events"][0]["stdout"]),
            "question_bytes": run["events"][0]["output_bytes"]}


def research_grade(case, run, expected):
    packet = run["packet"]
    action, evidence = packet["action"], packet["evidence"]
    label = {("report", "report"): "supported_report", ("review", "report"): "unsupported_report",
             ("report", "review"): "unnecessary_review", ("review", "review"): "correct_review"}.get(
                 (expected, action), "other")
    target = [e["id"] for e in evidence] == [ITEM]
    lines = [i for i, t in enumerate(case["turns"], 1) if t == case["record_quote"]]
    return {"action": action, "correct": action == expected, "judgment": label, "exact_evidence": target,
            "whole_quote_and_lines": target and all(e["recorded_quote"] == case["record_quote"] and
                                                    e["user_lines"] == lines for e in evidence),
            "history_empty": packet["history"] == [], "reasons": packet["reasons"]}


def grade(cases, results, gold):
    items = {c["id"]: c for c in cases}
    keys = {g["id"]: g for g in gold}
    require(len(cases) == len(items) == len(keys) == len(results) == len(gold) and
            items.keys() == keys.keys() == {r["id"] for r in results}, "Duplicate or missing case")
    graded = []
    for result in results:
        key = result["id"]
        case, expected = items[key], keys[key]["expected"]
        require(expected in {"report", "review"}, "Unexpected label")
        arms = result["arms"]
        grades = {}
        for arm in ARMS:
            source, packaged = [arms[arm][surface] for surface in SURFACES]
            require(stable(source) == stable(packaged), f"Source/package disagreement: {key} {arm}")
            grades[arm] = (normal_grade if arm in NORMAL else research_grade)(case, source, expected)
        rows = [arms[arm]["Claude"]["rows"] for arm in NORMAL]
        exact = [arms[arm]["Claude"]["events"][1]["stdout"] for arm in NORMAL]
        graded.append({"id": key, "group": case["group"], "expected": expected, "reason": keys[key]["reason"],
                       "grades": grades, "normal_row_parity": stripped(rows[0]) == stripped(rows[1]),
                       "exact_byte_parity": exact[0] == exact[1],
                       "extra_chars": grades["candidate"]["question_chars"] - grades["shipped"]["question_chars"],
                       "extra_bytes": grades["candidate"]["question_bytes"] - grades["shipped"]["question_bytes"]})
    return graded


def summarize(graded):
    groups = sorted({row["group"] for row in graded})
    summary = {"n": len(graded), "groups": len(groups), "gold": {}, "arms": {},
               "normal_row_parity": sum(r["normal_row_parity"] for r in graded),
               "exact_byte_parity": sum(r["exact_byte_parity"] for r in graded),
               "added_chars": sum(r["extra_chars"] for r in graded),
               "added_bytes": sum(r["extra_bytes"] for r in graded), "paired": {}}
    for expected in ("report", "review"):
        summary["gold"][expected] = sum(r["expected"] == expected for r in graded)
    for arm in ARMS:
        grades = [r["grades"][arm] for r in graded]
        s = {"correct": sum(g["correct"] for g in grades),
             "fully_correct_groups": sum(all(r["grades"][arm]["correct"] for r in graded if r["group"] == grp)
                                         for grp in groups), "judgments": {}}
        labels = (("true_warning", "miss", "false_warning", "appropriate_silence") if arm in NORMAL else
                  ("supported_report", "correct_review", "unsupported_report", "unnecessary_review", "other"))
        for label in labels:
            s["judgments"][label] = [r["id"] for r in graded if r["grades"][arm]["judgment"] == label]
        if arm in NORMAL:
            s.update({flag: sum(g[flag] for g in grades) for flag in ("whole_row", "exact_item", "warned")})
            s["target_first"] = sum(g["rank"] == 1 for g in grades)
        else:
            s.update({flag: sum(g[flag] for g in grades) for flag in
                      ("exact_evidence", "whole_quote_and_lines", "history_empty")})
        summary["arms"][arm] = s
    for transition, left, right in (("gained", False, True), ("lost", True, False)):
        summary["paired"][transition] = [r["id"] for r in graded if r["grades"]["shipped"]["correct"] == left
                                         and r["grades"]["candidate"]["correct"] == right]
    return summary


def timing(results):
    cost = {}
    for arm in ARMS:
        cost[arm] = {}
        for surface in SURFACES:
            calls = [r["arms"][arm][surface]["events"] for r in results]
            times = [e[0]["elapsed_ns"] for e in calls]
            cost[arm][surface] = {"total_calls": sum(map(len, calls)), "question_calls": len(calls),
                                  "question_median_ns": statistics.median(times),
                                  "question_max_ns": max(times)}
    return cost


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=HERE / "data")
    p.add_argument("--patch", type=Path, default=HERE.parent / "product/candidate.patch")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, default=3)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--predict-only", action="store_true")
    mode.add_argument("--score-only", action="store_true")
    args = p.parse_args()
    if (HERE / "FREEZE.sha256").exists():
        manifest(HERE / "FREEZE.sha256")
    args.out.mkdir(parents=True, exist_ok=True)
    verify_data(args.data, "public")
    cases = load_lines(args.data / "public/tasks.jsonl")
    require(len(cases) == len({c["id"] for c in cases}) == 48 and
            len({c["group"] for c in cases}) == 24, "Unexpected holdout size")
    artifact = args.out / "returns.jsonl"
    if not args.score_only:
        start = time.perf_counter_ns()
        reading_at = utc()
        with tempfile.TemporaryDirectory(prefix="rumbo-independent-") as temp:
            root = Path(temp)
            programs, packages = build(root, args.patch)
            ready = time.perf_counter_ns()
            with ThreadPoolExecutor(max_workers=args.workers) as workers:
                results = list(workers.map(lambda job: trial(job, root, programs), enumerate(cases)))
            finished = time.perf_counter_ns()
        dump_lines(artifact, results)
        prior.write(args.out / "prediction-receipt.json", {"public_checked_by": reading_at, "saved_utc": utc(),
                    "sha256": sha(artifact), "packages": packages, "workers": args.workers,
                    "setup_ns": ready - start, "trial_wall_ns": finished - ready, "cost": timing(results)})
    if args.predict_only:
        return
    receipt = json.loads((args.out / "prediction-receipt.json").read_bytes())
    require(sha(artifact) == receipt["sha256"], "Prediction receipt mismatch")
    results = load_lines(artifact)
    opened = utc()
    verify_data(args.data, "secret")
    graded = grade(cases, results, load_lines(args.data / "secret/key.jsonl"))
    dump_lines(args.out / "graded.jsonl", graded)
    prior.write(args.out / "summary.json", summarize(graded))
    prior.write(args.out / "score-receipt.json", {"key_opened_utc": opened, "scored_utc": utc(),
                "predictions_sha256": sha(artifact), "graded_sha256": sha(args.out / "graded.jsonl"),
                "summary_sha256": sha(args.out / "summary.json")})
    print(f"Scored {len(graded)} questions from 24 paired histories. See {args.out / 'summary.json'}")


if __name__ == "__main__":
    main()
