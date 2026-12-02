"""Verify two broad-check receipts from retained bytes, using only Python's standard library."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

PIN = "33e4da4068c4a71cf58c879240cd188bbf48e7ea"
PATCH = "b0c00759599406daf16d2b0148496ad50e516d3545aaf51d83d0e5f5fc1119a8"
SUITES = ("strict", "legacy", "wheel", "compile", "whitespace")
TERMINAL = {"complete", "timed_out", "not_started_cutoff"}
RAN = re.compile(r"^Ran ([0-9]+) tests? in ([0-9.]+)s")
VERBOSE = re.compile(r"^(test_.*?) \.\.\. (ok|FAIL|ERROR|skipped)(?=\s|$)")
VERBOSE_START = re.compile(r"^(test_[^\s(]+ \([^)]+\))")
VERBOSE_CONTINUATION = re.compile(r"(?:^| \.\.\. )(ok|FAIL|ERROR|skipped)(?:\s.*)?$")
HEADER = re.compile(r"^(FAIL|ERROR): (.+)$")
TEST_ID = re.compile(r"^(?:test_[^\s(]+) \(([^)]+)\)(.*)$")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test_id(text):
    match = TEST_ID.fullmatch(text)
    if match:
        return match[1] + match[2]
    return text


def parse_log(data):
    # Interleaved output can obscure verbose lines. The 'Ran' summary and the
    # observed count are separate measures; neither infers missing test outcomes.
    body = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    totals, statuses, headings = [], [], []
    ids = {kind: set() for kind in ("FAIL", "ERROR", "skipped")}
    observed_counts = Counter()
    completed_ids = set()
    pending = None
    single_line_finishes = 0
    for line in body.splitlines():
        match = RAN.match(line)
        if match:
            totals.append({"tests": int(match[1]), "seconds": float(match[2])})
            pending = None
        if line == "OK" or line.startswith(("OK (", "FAILED (", "STRICT QA FAILED")):
            statuses.append(line)
        start = VERBOSE_START.match(line)
        if start:
            pending = test_id(start[1])
        match = VERBOSE.match(line)
        outcome = None
        if match:
            label, outcome = match.groups()
            pending = test_id(label)
            single_line_finishes += 1
        elif pending:
            # A unittest description or an intervening warning can place the
            # verdict on a later line. Preserve the runner's single-line count
            # separately from the richer reconstruction of visible test IDs.
            trailing = VERBOSE_CONTINUATION.search(line)
            if trailing:
                outcome = trailing[1]
        if outcome and pending:
            observed_counts[outcome] += 1
            completed_ids.add(pending)
            if outcome in ids:
                ids[outcome].add(pending)
            pending = None
        match = HEADER.match(line)
        if match:
            pending = None
            kind, label = match.groups()
            headings.append(label)
            ids[kind].add(test_id(label))
    return {
        "sha256": sha(data), "bytes": len(data),
        "completed_test_summaries": totals, "status_lines": statuses,
        "finished_test_lines": single_line_finishes, "observed_failures": headings,
        "unique_verbose_completed_ids": len(completed_ids),
        "maximum_summarized_tests": max((s["tests"] for s in totals), default=None),
        "verbose_outcome_counts": dict(observed_counts), "observed_ids": {k: sorted(v) for k, v in ids.items()},
    }


def inspect_lane(root, lane, errors):
    receipt = root / (lane + ".json")
    data = receipt.read_bytes()
    rows = json.loads(data)
    if not isinstance(rows, list):
        raise ValueError(f"{receipt}: expected a list")
    names = [row["suite"] for row in rows]
    if names != list(SUITES[:len(names)]):
        errors.append(f"{lane}: unexpected suite sequence {names}")
    results = {}
    for suite in SUITES:
        row = next((r for r in rows if r["suite"] == suite), None)
        path = root / "logs" / f"{lane}-{suite}.log"
        if row is None:
            results[suite] = {"state": "not_yet_recorded"}
            if path.exists():
                errors.append(f"{lane}/{suite}: a physical log has no matching receipt entry")
            continue
        state = row.get("status", "in_progress")
        result = {"state": state}
        results[suite] = result
        if state not in TERMINAL | {"in_progress"}:
            errors.append(f"{lane}/{suite}: unknown status {state!r}")
        if state == "not_started_cutoff":
            if path.exists() or any(key in row for key in ("log", "exit_code", "completed_test_summaries")):
                errors.append(f"{lane}/{suite}: cutoff entry contains execution evidence")
            continue
        if row.get("log") != path.relative_to(root).as_posix():
            errors.append(f"{lane}/{suite}: receipt does not name its expected physical log")
        if not path.is_file():
            if state != "in_progress":
                errors.append(f"{lane}/{suite}: physical log missing")
            continue
        parsed = parse_log(path.read_bytes())
        result["log"] = parsed
        result["receipt_exit_code"] = row.get("exit_code")
        if state == "in_progress":
            if suite != names[-1]:
                errors.append(f"{lane}/{suite}: unfinished receipt is followed by another suite")
            continue
        for key in ("completed_test_summaries", "status_lines", "finished_test_lines", "observed_failures"):
            if key not in row or row[key] != parsed[key]:
                errors.append(f"{lane}/{suite}: {key} disagrees with physical log")
        for key, metric in (("log_sha256", "sha256"), ("log_bytes", "bytes")):
            if key in row and row[key] != parsed[metric]:
                errors.append(f"{lane}/{suite}: {key} disagrees with physical log")
        if type(row.get("exit_code")) is not int or not row.get("start") or not row.get("end"):
            errors.append(f"{lane}/{suite}: terminal execution lacks exit code or timestamps")
    return {"receipt_sha256": sha(data), "suites": results}


def compare_suites(left, right):
    comparisons = {}
    for suite in SUITES:
        base = left["suites"][suite]
        revised = right["suites"][suite]
        comparison = {"base_state": base["state"], "v2_state": revised["state"],
                      "both_complete": base["state"] == revised["state"] == "complete"}
        comparisons[suite] = comparison
        for key in ("maximum_summarized_tests", "finished_test_lines", "unique_verbose_completed_ids"):
            values = [r.get("log", {}).get(key) for r in (base, revised)]
            comparison[key] = {"base": values[0], "v2": values[1],
                               "equal": None if None in values else values[0] == values[1]}
        if "log" in base and "log" in revised:
            deltas = {}
            for outcome in ("FAIL", "ERROR", "skipped"):
                before = set(base["log"]["observed_ids"][outcome])
                after = set(revised["log"]["observed_ids"][outcome])
                deltas[outcome] = {"base_only": sorted(before - after), "v2_only": sorted(after - before),
                                   "common": sorted(before & after)}
            comparison["observed_id_comparison"] = deltas
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent,
                        help="Directory containing base.json, v2.json and logs/ (default: script directory)")
    parser.add_argument("--metadata", type=Path, help="Explicit environment metadata (default: environment.json when present)")
    parser.add_argument("--details", type=Path, help="Write detailed comparison JSON to a new file")
    parser.add_argument("--allow-live", action="store_true", help="Return success on a consistent, explicitly partial live snapshot")
    args = parser.parse_args()
    root = args.root.resolve()
    errors = []
    meta = args.metadata if args.metadata else root / "environment.json"
    report = {
        "metadata": {"present": False}, "errors": errors,
        "scope": "The verifier reparses retained output. Process exit codes and timestamps are runner-reported. "
                 "A consistent receipt can describe a failing or incomplete run.",
    }
    if args.metadata or meta.exists():
        data = meta.read_bytes()
        fields = json.loads(data)
        report["metadata"] = {"present": True, "sha256": sha(data), "pin": fields.get("pin"),
                              "patch_sha256": fields.get("patch_sha256")}
        if fields.get("pin") != PIN or fields.get("patch_sha256") != PATCH:
            errors.append("Metadata pin or patch digest differs from the frozen study")
    lanes = {name: inspect_lane(root, name, errors) for name in ("base", "v2")}
    live = any(r["state"] not in TERMINAL for lane in lanes.values() for r in lane["suites"].values())
    incomplete = {name: {s: r["state"] for s, r in lane["suites"].items() if r["state"] != "complete"}
                  for name, lane in lanes.items()}
    report.update(lanes=lanes, comparison=compare_suites(lanes["base"], lanes["v2"]),
                  live_snapshot=live, incomplete_suites=incomplete, log_receipts_consistent=not errors)
    if args.details:
        with args.details.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
            f.write("\n")
    print(json.dumps({"consistent": not errors, "live_snapshot": live, "metadata_verified": report["metadata"]["present"]
                      and report["metadata"].get("pin") == PIN and report["metadata"].get("patch_sha256") == PATCH,
                      "incomplete_suites": incomplete, "comparison": report["comparison"], "errors": errors}, indent=2))
    return 1 if errors else 2 if live and not args.allow_live else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Verification error: {exc}", file=sys.stderr)
        sys.exit(1)
