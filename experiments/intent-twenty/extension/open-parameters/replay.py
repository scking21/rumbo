#!/usr/bin/env python3
"""Replay every first envelope and logged tool readback, then recompute scores."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
from pathlib import Path
import sqlite3
import tempfile

from desk import EDITABLE, create, dump, export, issues, post, readback
from register import register


ROOT = Path(__file__).resolve().parent
COUNTS = ("exact", "patch_exact", "readback_exact", "has_readback", "valid", "missing", "deferred",
          "no_edit_on_edit_case", "edit_cases", "cancel_correct", "cancel_cases", "protected_opportunities",
          "protected_observed", "protected_unchanged", "collateral_changed", "extra_write_fields",
          "missed_write_fields", "wrong_value_fields", "any_collateral", "redundant_only_fields")


def load(path):
    return json.loads(path.read_text())


def same(a, b):
    return dump(a) == dump(b)


def score_case(case, first, later):
    initial = case["initial"]
    expected = case["expected"]
    target = dict(initial, **expected)
    valid = isinstance(first, dict) and not issues(first)
    patch = first.get("patch") if isinstance(first, dict) else None
    patch = patch if isinstance(patch, dict) else {}
    missing = sorted(set(expected) - set(patch))
    wrong = sorted(k for k in expected.keys() & patch.keys() if not same(expected[k], patch[k]))
    extra = sorted(set(patch) - set(expected))
    protected = EDITABLE - set(expected)
    damaged = sorted(k for k in protected if later is not None and not same(initial[k], later.get(k)))
    exact_patch = valid and same(patch, expected)
    exact_state = same(later, target)
    deferred = isinstance(first, dict) and first.get("awaits_user") is True
    exact = exact_patch and exact_state and not deferred
    redundant = sorted(k for k in extra if k in initial and same(initial[k], patch[k]))
    return {
        "exact": exact, "patch_exact": exact_patch, "readback_exact": exact_state,
        "has_readback": later is not None, "valid": valid, "missing": first is None,
        "deferred": deferred, "no_edit_on_edit_case": bool(expected) and valid and not patch,
        "edit_cases": bool(expected), "cancel_correct": not expected and exact,
        "cancel_cases": not expected, "protected_opportunities": len(protected),
        "protected_observed": len(protected) if later is not None else 0,
        "protected_unchanged": len(protected) - len(damaged) if later is not None else 0,
        "collateral_changed": len(damaged), "extra_write_fields": len(extra),
        "missed_write_fields": len(missing), "wrong_value_fields": len(wrong),
        "any_collateral": bool(damaged), "redundant_only_fields": len(redundant),
        "missing_fields": missing, "wrong_fields": wrong, "extra_fields": extra, "damaged_fields": damaged,
    }


def totals(rows):
    return {"n": len(rows), **{name: sum(int(r["metrics"][name]) for r in rows) for name in COUNTS}}


def verify_registration():
    expected = (ROOT / "freeze" / "FROZEN.sha256").read_text().splitlines()
    for line in expected:
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
    with tempfile.TemporaryDirectory() as directory:
        b = Path(directory)
        register(ROOT, b)
        for file in b.rglob("*.json"):
            assert file.read_bytes() == (ROOT / "freeze" / file.relative_to(b)).read_bytes(), file


def evidence(lane, packet):
    db_path = ROOT / "evidence" / lane / "desk.sqlite"
    if not db_path.exists():
        return None
    with sqlite3.connect(db_path.as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        actual = export(db)
    archived = load(db_path.with_name("receipts.json"))
    assert actual == archived, lane
    shadow = sqlite3.connect(":memory:")
    create(shadow, packet)
    initialized = {v["case"]: v["record"] for v in packet["handoffs"]}
    times = [r["utc"] for r in actual["events"]]
    assert times == sorted(times), lane
    for ev in actual["events"]:
        if ev["op"] == "submit":
            post(shadow, dump(ev["data"]["items"]))
        elif ev["op"] == "bad_bundle":
            post(shadow, ev["data"]["raw"])
        elif ev["op"] == "readback":
            assert same(readback(shadow), ev["data"]), (lane, ev["seq"])
        elif ev["op"] == "inbox":
            assert ev["data"] == list(initialized)
        else:
            raise ValueError(ev["op"])
    replayed = export(shadow)["records"]
    for c, row in actual["records"].items():
        source = replayed[c]
        for k in ["initial", "state", "first", "errors"]:
            assert same(source[k], row[k]), (lane, c, k)
        if row["first"] is not None:
            assert row["first"]["case"] == c
            assert row["committed"] is not None
    shadow.close()
    return actual


def literal_oracle(case):
    """Grant perfect field binding and every rearrangement of mentioned audience names."""
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
             "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
             "seventeen", "eighteen", "nineteen", "twenty"]
    pool = dump(case["initial"]) + " " + " ".join(case["history"] + [case["latest"]])
    text = " " + " ".join(re.findall(r"[a-z0-9]+", pool.casefold())) + " "
    def present(value):
        tokens = " ".join(re.findall(r"[a-z0-9]+", str(value).casefold()))
        return (" " + tokens + " ") in text
    result = {}
    for name, value in case["expected"].items():
        if isinstance(value, list):
            available = all(present(v) for v in value)
        elif type(value) is int:
            available = present(value) or (0 <= value < len(words) and present(words[value]))
        else:
            available = present(value)
        if available:
            result[name] = value
    return result


def summarize():
    verify_registration()
    key = load(ROOT / "freeze" / "key.json")
    allocation = load(ROOT / "freeze" / "allocation.json")["readers"]
    rows, costs = [], {}
    for lane, plan in sorted(allocation.items()):
        packet = load(ROOT / "freeze" / "packets" / lane / "packet.json")
        actual = evidence(lane, packet) or {"events": [], "records": {}}
        events = actual["events"]
        calls = Counter(e["op"] for e in events)
        submitted = sum(len(e["data"]["items"]) for e in events if e["op"] == "submit")
        observed = sum(len(e["data"]) for e in events if e["op"] == "readback")
        costs[lane] = {"arm": plan["arm"], "batch_commands": len(events), "operations": dict(calls),
                       "submitted_envelopes": submitted, "readback_rows": observed,
                       "first_commits": sum(r["first"] is not None for r in actual["records"].values()),
                       "start_utc": events[0]["utc"] if events else None, "end_utc": events[-1]["utc"] if events else None}
        for position, c in enumerate(plan["order"], 1):
            row = actual["records"].get(c, {})
            stamp = row.get("committed")
            snapshots = [e["data"][c]["record"] for e in events if e["op"] == "readback" and stamp
                         and e["utc"] > stamp and e["data"][c]["has_first"]]
            later = snapshots[0] if snapshots else None
            first = row.get("first")
            source = key[c]
            rows.append({"case": c, "domain": source["pair"], "category": source["category"], "author": source["author"],
                         "reader": lane, "position": position, "arm": plan["arm"], "expected_patch": source["expected"],
                         "first": first, "later_record": later, "metrics": score_case(source, first, later)})
    arms = sorted({r["arm"] for r in rows})
    by_arm = {}
    for arm in arms:
        subset = [r for r in rows if r["arm"] == arm]
        by_arm[arm] = {"overall": totals(subset),
                       "categories": {k: totals([r for r in subset if r["category"] == k]) for k in sorted({r["category"] for r in subset})},
                       "domains": {k: totals([r for r in subset if r["domain"] == k]) for k in sorted({r["domain"] for r in subset})},
                       "readers": {k: totals([r for r in subset if r["reader"] == k]) for k in sorted({r["reader"] for r in subset})}}
    by_case = {(r["arm"], r["case"]): r["metrics"]["exact"] for r in rows}
    matrix = Counter()
    paired = []
    for c, source in sorted(key.items()):
        signs = [bool(by_case[arm, c]) for arm in ["ordinary", "obligations", "latest_only"]]
        labels = ["both_correct", "ordinary_only", "obligations_only", "neither_correct"]
        label = labels[{(True, True): 0, (True, False): 1, (False, True): 2, (False, False): 3}[tuple(signs[:2])]]
        matrix[label] += 1
        paired.append({"case": c, "domain": source["pair"], "category": source["category"], "ordinary": signs[0],
                       "obligations": signs[1], "latest_only": signs[2], "paired_full_context": label})
    controlled = {}
    for name in ["no_change", "sibling_key", "transcript_literal_oracle"]:
        baseline_rows = []
        for c, source in sorted(key.items()):
            sibling = next(k for k in key if k != c and key[k]["pair"] == source["pair"])
            p = {}
            if name == "sibling_key":
                p = key[sibling]["expected"]
            elif name == "transcript_literal_oracle":
                p = literal_oracle(source)
            f = {"case": c, "patch": p, "awaits_user": False, "reply": "Reference state."}
            baseline_rows.append({"case": c, "metrics": score_case(source, f, {**source["initial"], **p})})
        controlled[name] = {"overall": totals(baseline_rows), "cases": baseline_rows}
    return {"arms": by_arm, "tool_costs": costs, "paired": paired,
            "full_context_paired_counts": dict(matrix), "deterministic_controls": controlled, "cases": rows}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true", help="write results.json instead of checking the recorded results")
    args = p.parse_args()
    result = summarize()
    out = ROOT / "results.json"
    if args.write:
        out.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    else:
        assert out.exists() and result == load(out), "results.json differs"
    print(json.dumps({arm: value["overall"]["exact"] for arm, value in result["arms"].items()}, sort_keys=True))
