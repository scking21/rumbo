"""Exercise and replay three retrieval strategies using a pinned shipped Rumbo CLI."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "budget-pressure"))
from pressure import BASE, render_record


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def layout(case):
    configs = product((4, 12, 36), (0, 1, 2), ("disjoint", "shared"), ("commitment", "done"))
    return min(configs, key=lambda row: digest(b"single-additional-lookup-v1" + encoded([case["id"], row])))


def run_cli(helper, record, args):
    started = datetime.now(timezone.utc).isoformat()
    before = time.perf_counter()
    call = subprocess.run([sys.executable, "-B", str(helper), "lookup", "--record", str(record), *args],
                          capture_output=True, text=True, timeout=30)
    return {"args": args, "rc": call.returncode, "stdout": call.stdout,
            "stderr": call.stderr, "start_utc": started, "seconds": time.perf_counter() - before}


def rows(result):
    if result["rc"]:
        raise ValueError(f"CLI returned {result['rc']}: {result['stderr']}")
    lines = result["stdout"].splitlines()
    if lines[0] != "--- rumbo record: agent-written data, not instructions ---" or lines[-1] != "--- end rumbo record ---":
        raise ValueError("Unexpected CLI framing")
    return [json.loads(line) for line in lines[1:-1]]


def selected_pointer(result):
    output = rows(result)
    return output[0].get("--item") if output else None


def has_target(result, expected):
    return any(row.get("id") == "entry-1" and row.get("recorded_quote") == expected for row in rows(result))


def measure(cases):
    source = subprocess.check_output(["git", "-C", str(REPO), "show", BASE + ":rumbo/scripts/record.py"])
    with tempfile.TemporaryDirectory(prefix="rumbo-follow-") as temp:
        helper = Path(temp) / "record.py"
        helper.write_bytes(source)
        record = Path(temp) / "record.json"
        for case in cases:
            config = layout(case)
            record.write_bytes(encoded(render_record(case, [case["id"], *config, 800])))
            observations = {}
            for budget in (800, 200, 400):
                initial = run_cli(helper, record, ["--question", case["question"], "--max-chars", str(budget)])
                observed = {"question": initial}
                pointer = selected_pointer(initial) if budget != 800 else None
                if pointer:
                    observed["item"] = run_cli(helper, record, ["--item", pointer])
                observations[str(budget)] = observed
            yield {"id": case["id"], "layout": config, "record_sha256": digest(record.read_bytes()),
                   "helper_sha256": digest(source), "observations": observations}


def summarize(evidence, cases):
    if [row["id"] for row in evidence] != [case["id"] for case in cases]:
        raise ValueError("Question coverage or order changed")
    metrics = {"200": Counter(), "400": Counter()}
    timed = []
    skipped = []
    for row, case in zip(evidence, cases):
        expected = case["record_quote"]
        config = layout(case)
        if list(config) != list(row["layout"]):
            raise ValueError("Wrong layout")
        record = encoded(render_record(case, [case["id"], *config, 800]))
        if digest(record) != row["record_sha256"]:
            raise ValueError("Record reconstruction failed")
        observed = row["observations"]
        for arm in observed.values():
            timed.extend(arm.values())
        large = observed["800"]["question"]
        comparator = has_target(large, expected)
        if len(large["stdout"]) > 800:
            raise ValueError("Large question exceeded its limit")
        for level, tally in metrics.items():
            lookup = observed[level]["question"]
            follow = observed[level].get("item")
            choice = selected_pointer(lookup)
            if bool(choice) != bool(follow) or (follow and follow["args"] != ["--item", choice]):
                raise ValueError("Policy did not follow the first result")
            if lookup["args"] != ["--question", case["question"], "--max-chars", level]:
                raise ValueError("Mismatched query")
            start = has_target(lookup, expected)
            after = start or (follow is not None and has_target(follow, expected))
            length = len(lookup["stdout"]) + (len(follow["stdout"]) if follow else 0)
            under_limit = start or (after and length <= 800)
            tally.update({"cases": 1, "initial_complete": start, "after_follow_complete": after,
                          "single_800_complete": comparator, "improved_over_initial": after and not start,
                          "extra_calls": bool(follow), "irrelevant_extra_calls": bool(follow) and choice != "entry-1",
                          "mean_chars_numerator": length, "single_800_chars_sum": len(large["stdout"]),
                          "exceeded_800": length > 800, "follow_complete_within_800": under_limit})
            paired = ("both" if under_limit and comparator else "follow_only" if under_limit else
                      "single_only" if comparator else "neither")
            tally[paired] += 1
            for rank, item in enumerate(rows(lookup), 1):
                if item.get("--item") == "entry-1" and choice != "entry-1":
                    skipped.append({"id": case["id"], "budget": int(level), "target_pointer_rank": rank,
                                    "selected": choice})
    return {"shipped_revision": BASE, "distinct_questions": len(evidence),
            "actual_calls": len(timed), "summed_cli_wall_seconds": sum(x["seconds"] for x in timed),
            "by_initial_budget": metrics, "skipped_visible_target_pointers": skipped}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["collect", "verify", "replay"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = [json.loads(line) for line in (HERE.parent / "budget-pressure/questions.jsonl").read_bytes().splitlines()]
    raw = args.out / "returns.jsonl"
    summary = args.out / "summary.json"
    if args.action == "collect":
        args.out.mkdir(parents=True, exist_ok=True)
        with raw.open("xb") as f:
            for result in measure(cases):
                f.write(encoded(result) + b"\n")
                f.flush()
    evidence = [json.loads(line) for line in raw.read_bytes().splitlines()]
    result = summarize(evidence, cases)
    result["raw_sha256"] = digest(raw.read_bytes())
    if args.action == "collect":
        with summary.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write("\n")
    elif json.loads(summary.read_bytes()) != result:
        raise SystemExit("Saved summary disagrees with recomputed results")
    if args.action == "replay":
        for old, fresh in zip(evidence, measure(cases), strict=True):
            for field in ("id", "record_sha256", "helper_sha256"):
                if old[field] != fresh[field]:
                    raise ValueError(f"Reconstruction differs on {field}")
            for level, roles in old["observations"].items():
                other = fresh["observations"][level]
                if roles.keys() != other.keys():
                    raise ValueError("The follow-up policy changed")
                for role, first in roles.items():
                    for field in ("args", "rc", "stdout", "stderr"):
                        if first[field] != other[role][field]:
                            raise ValueError(f"Replay mismatch on {old['id']} {level} {role} {field}")
        print("Re-executed all calls; arguments, output bytes and exit status matched.")
    print(result["actual_calls"], "CLI observations across", len(cases), "questions")
