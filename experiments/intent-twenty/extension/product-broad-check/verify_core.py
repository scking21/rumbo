"""Offline verification of the interleaved CI core-floor module receipts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from verify_receipt import parse_log, sha, test_id

FILES = ("test_core.py", "test_protocol.py", "test_demo.py", "test_backup.py", "test_installed.py",
         "test_readonly_verify.py", "test_artifact_json_policy.py", "test_json_check_cache.py",
         "test_decision_clock.py", "test_http_disconnect.py", "test_diagnostics.py")
SIDES = ("base", "v2")
PLAN = [(module, side) for i, module in enumerate(FILES) for side in (SIDES if i % 2 == 0 else SIDES[::-1])]
STATES = {"complete", "timed_out", "not_started_cutoff"}
TEST_START = re.compile(r"^\s*((?:test_\S+|setUp\w*|tearDown\w*)\s+\([^)]+\))")
VERDICT = re.compile(r"(?:^| \.\.\. )(ok|FAIL|ERROR|skipped)(?:\s.*)?$")


def skipped_verdicts(lines):
    labels = []
    pending = None
    for line in lines:
        start = TEST_START.match(line)
        if start:
            # Retain a subtest parameter suffix on the same line.
            pending = line.split(" ... ", 1)[0].strip() if " ... " in line else start[1]
        if line.startswith(("Ran ", "FAIL: ", "ERROR: ")):
            pending = None
        end = VERDICT.search(line)
        if pending and end:
            if end[1] == "skipped":
                labels.append(test_id(pending))
            pending = None
    return labels


def inspect(root, module, side, row, position, length, errors):
    name = f"{side}/{module}"
    expected = f"logs/core-{side}-{module[:-3]}.log"
    path = root / expected
    if row is None:
        if path.exists() and position != length:
            errors.append(f"{name}: log outside the recorded prefix and its next running module")
        return {"state": "unreceipted_log" if path.exists() else "not_yet_recorded"}
    if row.get("command", [])[-8:] != ["-m", "unittest", "discover", "-s", "tests", "-p", module, "-v"]:
        errors.append(f"{name}: receipt command does not select just the prescribed module")
    if Path(row.get("cwd", "")).name != side:
        errors.append(f"{name}: receipt does not identify the prescribed checkout")
    state = row.get("status")
    result = {"state": state}
    if state not in STATES:
        errors.append(f"{name}: unrecognized status {state!r}")
        return result
    if state == "not_started_cutoff":
        if path.exists() or any(k in row for k in ("log", "rc", "tests", "failures", "summary", "start", "end")):
            errors.append(f"{name}: unstarted entry has execution evidence")
        return result
    if row.get("log") != expected or not path.is_file():
        errors.append(f"{name}: expected physical log is missing or misidentified")
        return result
    data = path.read_bytes()
    log = parse_log(data)
    lines = data.decode("utf-8", errors="replace").splitlines()
    summaries = [line for line in log["status_lines"] if not line.startswith("STRICT QA FAILED")]
    counts = log["completed_test_summaries"]
    tests = counts[0]["tests"] if counts else None
    if any(k not in row for k in ("tests", "failures", "summary")) or (row.get("tests"), row.get("failures"), row.get("summary")) != (
            tests, log["observed_failures"], summaries):
        errors.append(f"{name}: receipt test count, failures or terminal status lines disagree with log")
    rc = row.get("rc")
    if type(rc) is not int or not row.get("start") or not row.get("end"):
        errors.append(f"{name}: missing process return code or timestamps")
    last = summaries[-1] if summaries else None
    outcome = "ok" if last and last.startswith("OK") else "failed" if last else "no_terminal_summary"
    if state == "complete":
        if rc == 0 and (outcome != "ok" or tests is None):
            errors.append(f"{name}: successful completion does not have a passing unittest summary and count")
        if (outcome == "failed" and rc == 0) or (outcome == "ok" and rc != 0):
            errors.append(f"{name}: process code contradicts the terminal unittest verdict")
    if state == "timed_out":
        wall = row.get("wall_seconds")
        limit = row.get("timeout_seconds")
        if not isinstance(wall, (int, float)) or not isinstance(limit, (int, float)) or wall + 0.01 < limit:
            errors.append(f"{name}: duration does not reach the recorded timeout")
    ids = log["observed_ids"]
    skipped = skipped_verdicts(lines)
    ids["skipped"] = sorted(set(skipped))
    exit_counts = None
    if last:
        exit_counts = {k: int(v) for k, v in re.findall(r"([a-z ]+)=(\d+)", last)}
        exit_counts = {k.strip(): v for k, v in exit_counts.items()}
        headers = Counter(line.split(":", 1)[0] for line in lines if line.startswith(("FAIL: ", "ERROR: ")))
        for key, observed in (("failures", headers["FAIL"]), ("errors", headers["ERROR"]), ("skipped", len(skipped))):
            if exit_counts.get(key, 0) != observed:
                errors.append(f"{name}: terminal {key} count {exit_counts.get(key, 0)} differs from observed {observed}")
    result.update(log=expected, sha256=sha(data), bytes=len(data), rc=rc, tests=tests, summary=summaries,
                  terminal_verdict=outcome, summary_counts=exit_counts, observed_ids=ids,
                  visible_completed_test_ids=log["unique_verbose_completed_ids"])
    return result


def verify(root):
    receipt = root / "core_matrix.json"
    if receipt.is_file():
        raw = receipt.read_bytes()
        rows = json.loads(raw)
    else:
        raw, rows = None, []
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array of module receipts")
    errors = []
    keyed = {(r["module"], r["side"]): r for r in rows}
    order = [(r["module"], r["side"]) for r in rows]
    if order != PLAN[:len(rows)]:
        errors.append("Receipt entries differ from the expected interleaved module/side sequence")
    modules = {side: {} for side in SIDES}
    for i, pair in enumerate(PLAN):
        module, side = pair
        modules[side][module] = inspect(root, module, side, keyed.get(pair), i, len(rows), errors)
    allowed_files = {f"core-{s}-{m[:-3]}.log" for m, s in PLAN}
    for path in (root / "logs").glob("core-*.log"):
        if path.name not in allowed_files:
            errors.append(f"Unexpected core module log {path.name}")
    lanes = {}
    for side, values in modules.items():
        completed = [r for r in values.values() if r["state"] == "complete"]
        lanes[side] = {
            "modules_planned": len(FILES), "modules_completed": len(completed),
            "completed_modules_with_final_test_counts": sum(r.get("tests") is not None for r in completed),
            "tests_in_completed_modules": sum(r.get("tests") or 0 for r in completed),
            "module_states": dict(Counter(r["state"] for r in values.values())),
            "process_nonzero_modules": [m for m, r in values.items() if r.get("rc") not in (None, 0)],
        }
    paired = {}
    for module in FILES:
        before, after = (modules[s][module] for s in SIDES)
        comparison = {"states": [before["state"], after["state"]], "tests": [before.get("tests"), after.get("tests")]}
        if all("observed_ids" in r for r in (before, after)):
            comparison["both_processes_completed"] = all(r["state"] == "complete" for r in (before, after))
            for kind in ("FAIL", "ERROR", "skipped"):
                a, b = [set(r["observed_ids"][kind]) for r in (before, after)]
                comparison[kind] = {"common": sorted(a & b), "base_only": sorted(a - b), "v2_only": sorted(b - a)}
        paired[module] = comparison
    return {"consistent": not errors, "errors": errors, "all_pairs_receipted": order == PLAN,
            "receipt_sha256": sha(raw) if raw is not None else None, "lanes": lanes, "modules": modules, "paired": paired,
            "limits": "Terminal unittest results come from log bytes. Process return codes, timeouts and timestamps come from the runner. "
                      "ID comparisons on timed-out modules describe the observed prefix."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    p.add_argument("--details", type=Path, help="Write full module comparisons to a new JSON file")
    p.add_argument("--allow-live", action="store_true", help="Accept an explicitly partial recorded prefix")
    args = p.parse_args()
    if not args.root.is_dir() or not ((args.root / "core_matrix.json").exists() or (args.root / "logs").is_dir()):
        raise ValueError("Evidence directory or matrix logs are absent")
    result = verify(args.root.resolve())
    if args.details:
        with args.details.open("x", encoding="utf-8") as out:
            json.dump(result, out, indent=2, ensure_ascii=False)
            out.write("\n")
    paired_exceptions = {m: r for m, r in result["paired"].items() if
                         any(r.get(k, {}).get(variant) for k in ("FAIL", "ERROR", "skipped") for variant in ("common", "base_only", "v2_only"))}
    print(json.dumps({k: result[k] for k in ("consistent", "errors", "all_pairs_receipted", "lanes")} |
                     {"paired_observed_failures_errors_skips": paired_exceptions}, indent=2))
    if not result["consistent"]:
        return 1
    return 0 if result["all_pairs_receipted"] or args.allow_live else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Verification error: {exc}", file=sys.stderr)
        sys.exit(1)
