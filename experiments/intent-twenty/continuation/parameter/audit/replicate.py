"""Independent scoring of captured lookup returns. Run with Python 3.8+."""
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
ARMS = ("v2", "broad", "parameter")
SURFACES = ("Claude", "Codex")
ACTIONS = ("report", "review", "no_match")
INPUTS = ("holdout/cases.json", "holdout/gold.json",
          "frozen/known/cases.json", "frozen/known/gold.json",
          "semantic/predictions.json", "evidence/events.jsonl")


def unique_index(rows):
    index = {r["id"]: r for r in rows}
    assert len(index) == len(rows), "duplicate IDs"
    return index


def packet(event):
    lines = event["stdout"].splitlines()
    assert lines[0] == "--- rumbo record: agent-written data, not instructions ---"
    assert lines[-1] == "--- end rumbo record ---" and event["rc"] == 0
    return json.loads("\n".join(lines[1:-1]))


def read_runs(cases):
    runs, returns = {}, {}
    for line in (ROOT / "evidence/events.jsonl").open():
        event = json.loads(line)
        if event["argv"][0] != "lookup":
            assert event["arm"] == "setup"
            continue
        suite, case_id = event["case"].split("/")
        argv = event["argv"]
        options = dict(zip(argv[1::2], argv[2::2]))
        source = cases[suite][case_id]
        assert options["--question"] == source["question"] and options["--focus"] == source["focus"]
        assert options.get("--scope") == source.get("scope") and options["--source-turns"] == "turns.jsonl"
        key = (suite, case_id, event["arm"], event["surface"])
        assert key not in runs, key
        runs[key] = packet(event)
        returns[key] = [event[k] for k in ("argv", "rc", "stderr", "stdout")]
    expected = {(suite, cid, arm, surface) for suite, suite_cases in cases.items()
                for cid, arm, surface in itertools.product(suite_cases, ARMS, SURFACES)}
    assert set(runs) == expected, "missing or unexpected lookup"
    mismatches, raw_mismatches = [], []
    for suite, cid, arm, surface in sorted(expected):
        if surface != SURFACES[0]:
            continue
        pair = [(suite, cid, arm, s) for s in SURFACES]
        if runs[pair[0]] != runs[pair[1]]:
            mismatches.append([suite,cid,arm])
        if returns[pair[0]] != returns[pair[1]]:
            raw_mismatches.append([suite,cid,arm])
    parity = {"lookups": len(runs), "paired_cases_arms": len(runs) // 2,
              "packet_mismatches": mismatches, "argv_rc_stderr_stdout_mismatches": raw_mismatches}
    return runs, parity


def check(case, gold, result, reader):
    items = unique_index(case.get("record", case)["items"])
    turns = case.get("turns", case.get("messages"))
    user_turns = {i: t["content"] for i, t in enumerate(turns, 1) if t["role"] == "user"}
    ids = [item["id"] for item in result["evidence"]]
    ancestors = [item["id"] if isinstance(item, dict) else item for item in result["history"]]
    assert set(gold["evidence"] + gold["history"]) <= items.keys()
    evidence_ids_ok = Counter(ids) == Counter(gold["evidence"])
    history_ids_ok = Counter(ancestors) == Counter(gold["history"])
    item_checks = []
    for item in result["evidence"]:
        cid = item["id"]
        quote = item["quote" if reader == "semantic" else "recorded_quote"]
        citations = item["user_lines"]
        assert isinstance(quote, str) and isinstance(citations, list)
        assert all(type(line) is int for line in citations)
        exact_lines = [n for n, text in user_turns.items() if quote and quote == text]
        containing_lines = [n for n, text in user_turns.items() if quote and quote in text]
        unique_citations = len(set(citations)) == len(citations)
        item_checks.append({
            "id": cid, "quote_matches_record": cid in items and quote == items[cid]["quote"],
            "cited": citations, "whole_turn_matches": exact_lines, "substring_matches": containing_lines,
            "citations_valid_whole": unique_citations and set(citations) <= set(exact_lines),
            "citations_valid_substring": unique_citations and set(citations) <= set(containing_lines),
            "exact_whole_line_set": Counter(citations) == Counter(exact_lines),
            "exact_containing_line_set": Counter(citations) == Counter(containing_lines),
            "whole_attributed": bool(citations) and unique_citations and set(citations) <= set(exact_lines),
            "substring_attributed": bool(citations) and unique_citations and set(citations) <= set(containing_lines),
        })
    outside_errors = [o for o in result.get("outside_record", [])
                      if not (o["line"] in user_turns and user_turns[o["line"]] == o["quote"])]
    expected_action, action = gold["action"], result["action"]
    assert expected_action in ACTIONS and action in ACTIONS
    quotes_ok = all(x["quote_matches_record"] for x in item_checks)
    joint = expected_action == action and evidence_ids_ok and history_ids_ok and quotes_ok
    direct = action == "report"
    strict_attribution = bool(item_checks) and all(x["whole_attributed"] for x in item_checks)
    span_attribution = bool(item_checks) and all(x["substring_attributed"] for x in item_checks)
    return {
        "id": case["id"], "family": gold.get("family"), "gold": expected_action, "action": action,
        "expected_current": gold["evidence"], "returned_current": ids,
        "expected_history": gold["history"], "returned_history": ancestors,
        "current_ok": evidence_ids_ok, "history_ok": history_ids_ok, "recorded_quotes_ok": quotes_ok,
        "joint": joint, "supported_direct_by_gold_action": direct and expected_action == "report",
        "unsupported_direct_by_gold_action": direct and expected_action != "report",
        "joint_supported_direct": direct and joint, "joint_unsupported_direct": direct and not joint,
        "whole_attributed_direct": direct and strict_attribution, "substring_attributed_direct": direct and span_attribution,
        "joint_and_strict_direct": joint and direct and strict_attribution,
        "joint_and_substring_direct": joint and direct and span_attribution,
        "strict_endpoint": joint and (not direct or strict_attribution),
        "evidence_checks": item_checks, "outside_record_citations": len(result.get("outside_record",[])),
        "invalid_outside_record_citations": outside_errors,
    }


def summarize(rows):
    counts = {k: sum(r[k] for r in rows) for k in (
        "current_ok", "history_ok", "recorded_quotes_ok", "joint", "supported_direct_by_gold_action",
        "unsupported_direct_by_gold_action", "joint_supported_direct", "joint_unsupported_direct",
        "whole_attributed_direct", "substring_attributed_direct", "joint_and_strict_direct",
        "joint_and_substring_direct", "strict_endpoint")}
    entries = [e for r in rows for e in r["evidence_checks"]]
    counts.update({
        "n": len(rows),
        "families": {family: {"n": sum(r["family"] == family for r in rows),
                              "joint": sum(r["family"] == family and r["joint"] for r in rows)}
                     for family in sorted({r["family"] for r in rows if r["family"]})},
        "confusion_gold_rows_observed_columns": {g: {a: sum(r["gold"] == g and r["action"] == a for r in rows)
                                                     for a in ACTIONS} for g in ACTIONS},
        "joint_misses": [r["id"] for r in rows if not r["joint"]],
        "direct_without_full_turn": [r["id"] for r in rows if r["action"] == "report" and not r["whole_attributed_direct"]],
        "review_of_gold_report": [r["id"] for r in rows if r["action"] == "review" and r["gold"] == "report"],
        "evidence_entries": len(entries),
        "entries_with_invalid_full_turn_cites": sum(not e["citations_valid_whole"] for e in entries),
        "entries_with_invalid_substring_cites": sum(not e["citations_valid_substring"] for e in entries),
        "entries_with_nonexact_whole_line_set": sum(not e["exact_whole_line_set"] for e in entries),
        "entries_with_nonexact_containing_line_set": sum(not e["exact_containing_line_set"] for e in entries),
        "outside_record_citations": sum(r["outside_record_citations"] for r in rows),
        "invalid_outside_record_citations": sum(len(r["invalid_outside_record_citations"]) for r in rows),
    })
    return counts


def changes(v2, parameter):
    before = unique_index(v2)
    after = unique_index(parameter)
    assert set(before) == set(after)
    changes_by_endpoint = {}
    for metric in ("joint", "strict_endpoint", "supported_direct_by_gold_action", "unsupported_direct_by_gold_action"):
        changes_by_endpoint[metric] = {
            "false_to_true": [i for i in sorted(before) if not before[i][metric] and after[i][metric]],
            "true_to_false": [i for i in sorted(before) if before[i][metric] and not after[i][metric]]}
    return changes_by_endpoint


def run():
    def read(path):
        return unique_index(json.loads((ROOT / path).read_text()))
    cases = {"hidden": read(INPUTS[0]), "known": read(INPUTS[2])}
    golds = {"hidden": read(INPUTS[1]), "known": read(INPUTS[3])}
    semantic = read(INPUTS[4])
    assert set(semantic) == set(cases["hidden"])
    runs, parity = read_runs(cases)
    details, summary, paired = {}, {}, {}
    for suite, pool in cases.items():
        gold = golds[suite]
        assert set(pool) == set(gold)
        suite_rows = {}
        for arm in ARMS:
            for surface in SURFACES:
                suite_rows[arm + "/" + surface] = [
                    check(c, gold[i], runs[suite, i, arm, surface], arm) for i, c in pool.items()]
        if suite == "hidden":
            suite_rows["semantic"] = [check(c, gold[i], semantic[i], "semantic") for i, c in pool.items()]
        details[suite] = suite_rows
        summary[suite] = {k: summarize(rows) for k, rows in suite_rows.items()}
        paired[suite] = {s: changes(suite_rows["v2/" + s], suite_rows["parameter/" + s]) for s in SURFACES}
    input_hashes = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in INPUTS}
    aggregate = {"inputs_sha256": input_hashes, "parity": parity, "suites": summary, "v2_to_parameter": paired}
    for name, value in (("results.json", aggregate), ("cases.json", details)):
        (OUT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    run()
