"""Score frozen synthetic reader decisions, and replay the event replies.

Run python -B score.py --root OPERATOR --out DIRECTORY. A successful run writes
DIRECTORY/scores.json. Use the study's native renderer replay to authenticate
the baseline and lookup files against the pinned implementation.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from candidate import render as render_candidate


ROOT = Path(__file__).resolve().parent
ARMS = ("baseline", "candidate")
ADAPTERS = ("Claude", "Codex")
SCORES = ("operational_exact", "independent_exact", "joint_exact")
DIRECTIONS = ("false_execution", "repeated_clarification")
CUTOFF = datetime(2026, 12, 1, 22, tzinfo=timezone.utc)
TRUNCATED = "…(truncated)"


def read_text(path):
    # Preserve CRLF and all other bytes while computing delivered sizes and hashes.
    return path.read_bytes().decode("utf-8")


def read_json(path):
    return json.loads(read_text(path))


def wire(reply):
    raw = reply.encode("utf-8")
    return {"response_chars": len(reply), "response_bytes": len(raw),
            "response_sha256": hashlib.sha256(raw).hexdigest()}


def universal_newlines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def display(value):
    encoded = json.dumps(value, ensure_ascii=False)
    return "".join(char if char.isprintable() else json.dumps(char)[1:-1] for char in encoded)


def inventory(view, record, key):
    """Attribute complete row and evidence lines to their record items."""
    lines = set(view.split("\n"))
    lines.update(line.removesuffix(TRUNCATED) for line in tuple(lines) if line.endswith(TRUNCATED))
    rows, quotes, statuses = [], [], Counter()
    for item in record["items"]:
        ident = item["id"]
        label = ident if re.fullmatch(r"[\w.-]+", ident) else display(ident)
        summary = item["text"]
        summary = summary if summary.isprintable() else display(summary)
        row = f"[{item['status']}] {label} {summary}"
        if item.get("scope"):
            scope = item["scope"]
            row += f" (scope: {scope if scope.isprintable() else display(scope)})"
        if row in lines:
            rows.append(ident)
            statuses[item["status"]] += 1
        if f"Recorded quote {label}: {display(item['quote'])}" in lines:
            quotes.append(ident)
    data = {"rows": sorted(rows), "quotes": sorted(quotes), "row_count": len(rows),
            "quote_count": len(quotes), "view_chars": len(view),
            "view_bytes": len(view.encode("utf-8")), "rows_by_status": dict(sorted(statuses.items()))}
    for role in ("target", "adjacent"):
        ident = key.get(role + "_item") if key is not None else None
        data[role + "_row"] = ident in rows if ident is not None else None
        data[role + "_quote"] = ident in quotes if ident is not None else None
    return data


def idlist(value):
    return isinstance(value, list) and all(isinstance(i, str) for i in value)


def validate_key(key):
    if (not isinstance(key, dict) or key.get("action") not in ("act", "ask")
            or not all(idlist(key.get(field)) for field in ("ids", "completed"))):
        raise ValueError("key requires action and lists of primary/independent IDs")
    for field in ("target_item", "adjacent_item"):
        if not isinstance(key.get(field), str):
            raise ValueError(f"key requires a string {field}")
    return key


def score(raw, key):
    try:
        obj = json.loads(raw)
    except (TypeError, ValueError):
        obj = None
    fields = obj if isinstance(obj, dict) else {}
    action = fields.get("action")
    ids, message, completed = (fields.get(k) for k in ("ids", "message", "completed"))
    mode_exact = action == key["action"]
    ids_exact = idlist(ids) and set(ids) == set(key["ids"])
    message_exact = (isinstance(message, str) and action in ("act", "ask")
                     and ("?" in message) == (action == "ask")
                     and all(re.search(r"(?<!\w)" + re.escape(i) + r"(?!\w)", message)
                             for i in key["ids"]))
    independent = idlist(completed) and set(completed) == set(key["completed"])
    operational = mode_exact and ids_exact and message_exact
    return {"submission": obj if obj is not None else raw,
            "valid_fields": action in ("act", "ask") and idlist(ids)
                            and idlist(completed) and isinstance(message, str),
            "mode_exact": mode_exact, "primary_ids_exact": ids_exact, "message_exact": message_exact,
            "operational_exact": operational, "independent_exact": independent,
            "joint_exact": operational and independent,
            "false_execution": key["action"] == "ask" and action == "act",
            "repeated_clarification": key["action"] == "act" and action == "ask"}


def index_allocations(allocation):
    assignments = {}
    for reader, shift in allocation.items():
        arm = shift["arm"]
        if arm not in ARMS:
            raise ValueError(f"unknown arm {arm!r} for {reader}")
        seen = set()
        for index, order in enumerate(shift["orders"]):
            case, adapter = order["case"], order["adapter"]
            if adapter not in ADAPTERS or case in seen:
                raise ValueError(f"invalid or repeated reader order {reader}/{case}/{adapter}")
            cell = case, adapter, arm
            if cell in assignments:
                raise ValueError(f"duplicate assignment {cell}")
            assignments[cell] = (reader, index + 1)
            seen.add(case)
    return assignments


def load_input(path, decode, errors):
    try:
        return decode(path)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as err:
        errors.append(f"{path.name}: {err.strerror if isinstance(err, OSError) else err}")
        return None


def load_inputs(root, cases):
    source = {}
    issues = []
    for case in cases:
        folder = root / "rendered" / case
        common_errors = []
        desk = load_input(folder / "desk.txt", read_text, common_errors)
        key = load_input(folder / "key.json", lambda p: validate_key(read_json(p)), common_errors)
        record = load_input(folder / "record.json", read_json, common_errors)
        for adapter in ADAPTERS:
            adapter_dir = folder / adapter
            errors = common_errors.copy()
            views = {arm: load_input(adapter_dir / f"{arm}.txt", read_text, errors) for arm in ARMS}
            lookups = load_input(adapter_dir / "lookups.json", read_json, errors)
            physical, delta = {}, None
            if record is not None:
                try:
                    status = {it["id"]: it["status"] for it in record["items"]}
                    if len(status) != len(record["items"]):
                        raise ValueError("duplicate record item ID")
                    if key is not None:
                        for field in ("target_item", "adjacent_item"):
                            if key[field] not in status:
                                raise ValueError(f"{field} {key[field]!r} absent from record")
                    if lookups is not None and (set(lookups) != set(status) or
                            not all(isinstance(v, str) for v in lookups.values())):
                        raise ValueError("exact lookup table does not cover the record IDs")
                    physical = {arm: inventory(view, record, key) for arm, view in views.items()
                                if view is not None}
                    if len(physical) == 2:
                        if views["candidate"] != render_candidate(record, views["baseline"]):
                            raise ValueError("candidate bytes disagree with frozen renderer")
                        if len(views["candidate"]) > len(views["baseline"]):
                            raise ValueError("candidate exceeds baseline character bound")
                        before_status, after_status = (set(physical[a]["rows_by_status"]) for a in ARMS)
                        delta = {"same_view": views["baseline"] == views["candidate"],
                                 "statuses_lost_entirely": sorted(before_status - after_status),
                                 "newly_represented_statuses": sorted(after_status - before_status)}
                        for role in ("rows", "quotes"):
                            before, after = (set(physical[a][role]) for a in ARMS)
                            for verb, changed in (("dropped", before-after), ("gained", after-before)):
                                delta[f"{verb}_{role}"] = sorted(changed)
                                delta[f"{verb}_{role}_by_status"] = dict(sorted(
                                    Counter(status[i] for i in changed).items()))
                except (ValueError, KeyError, AttributeError, TypeError) as err:
                    errors.append(str(err))
            if errors:
                issues.append({"case": case, "adapter": adapter, "reasons": errors})
            source[case, adapter] = dict(desk=desk, key=key, views=views, lookups=lookups,
                                         physical=physical, delta=delta, issues=errors)
    return source, issues


def replay(allocation, source, events):
    """Enforce the reader/arm/order binding and reconstruct every successful reply."""
    cursor, opened, previous = Counter(), set(), {}
    previous_monotonic = None
    cells, terminal, audit = defaultdict(list), [], []
    for line, event in enumerate(events, 1):
        try:
            reader, arm, kind = (event[k] for k in ("reader", "arm", "kind"))
            args, accepted = event["args"], event["accepted"]
            if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
                raise ValueError("invalid args")
            if type(accepted) is not bool:
                raise ValueError("accepted must be a boolean")
            utc = datetime.fromisoformat(event["utc"].replace("Z", "+00:00"))
            if utc.tzinfo is None or utc >= CUTOFF or (reader in previous and utc < previous[reader]):
                raise ValueError("invalid event chronology or cutoff")
            previous[reader] = utc
            monotonic = event.get("monotonic_ns")
            if monotonic is not None:
                if type(monotonic) is not int or (previous_monotonic is not None and monotonic < previous_monotonic):
                    raise ValueError("invalid monotonic event chronology")
                previous_monotonic = monotonic
            shift = allocation[reader]
            if shift["arm"] != arm:
                raise ValueError("arm disagrees with allocation")
            slot = cursor[reader]
            end = slot == len(shift["orders"])
            case, adapter = event.get("case"), event.get("adapter")
            if end:
                if kind != "complete" or case is not None or adapter is not None or not accepted:
                    raise ValueError("invalid post-shift request")
                reply = "Shift complete.\n"
            else:
                order = shift["orders"][slot]
                if (case, adapter) != (order["case"], order["adapter"]):
                    raise ValueError("event disagrees with current order")
                doc = source[case, adapter]
                if kind != (args[0] if args else "invalid"):
                    raise ValueError("kind disagrees with command")
                expected_accept = False
                if args == ["open"]:
                    if "first_open" in event and event["first_open"] is not (reader not in opened):
                        raise ValueError("first_open disagrees with order history")
                    # service.py opens the packet files in universal-newline text mode.
                    reply = universal_newlines(doc["desk"]) + "\n" + universal_newlines(doc["views"][arm])
                    opened.add(reader)
                    expected_accept = True
                elif reader not in opened:
                    reply = "Open the current work order first.\n"
                elif len(args) == 3 and args[:2] == ["lookup", "--item"]:
                    expected_accept = args[2] in doc["lookups"]
                    reply = doc["lookups"][args[2]] if expected_accept else "Unknown record item.\n"
                elif len(args) == 2 and args[0] == "submit":
                    reply = "Submitted.\n"
                    expected_accept = True
                    cursor[reader] += 1
                    opened.remove(reader)
                else:
                    reply = "Use open, lookup --item ID, or submit JSON.\n"
                if expected_accept != accepted:
                    raise ValueError("acceptance disagrees with order state and command")
                if not accepted and event["response_error"] != reply:
                    raise ValueError("logged rejection text disagrees with desk command")
            for field, value in wire(reply).items():
                if type(event[field]) is not type(value) or event[field] != value:
                    raise ValueError(f"{field} disagrees with replay")
            item = dict(event, event_line=line)
            audit.append(item)
            if end:
                terminal.append(item)
            else:
                cells[case, adapter, arm].append(item)
        except (KeyError, IndexError, ValueError, TypeError, AttributeError) as err:
            raise ValueError(f"events.jsonl line {line}: {err}") from err
    return cells, terminal, audit


def costs(events):
    out = {}
    for channel in ("open", "lookup", "submit"):
        calls = [e for e in events if e["kind"] == channel]
        for name, subset in (("all", calls), ("accepted", [e for e in calls if e["accepted"]]),
                             ("rejected", [e for e in calls if not e["accepted"]])):
            out[channel + "_" + name + "_calls"] = len(subset)
            for unit in ("chars", "bytes"):
                out[channel + "_" + name + "_" + unit] = sum(e["response_" + unit] for e in subset)
    return out


def cell_ledger(cases, source, assignments, events):
    ledger = []
    for case in cases:
        for adapter in ADAPTERS:
            doc = source[case, adapter]
            for arm in ARMS:
                cell = case, adapter, arm
                reader, position = assignments.get(cell, (None, None))
                stream = events.get(cell, [])
                opens = [e for e in stream if e["kind"] == "open" and e["accepted"]]
                subs = [e for e in stream if e["kind"] == "submit" and e["accepted"]]
                refs = [e["args"][2] for e in stream if e["kind"] == "lookup" and e["accepted"]]
                key = doc["key"]
                row = {"case": case, "adapter": adapter, "arm": arm, "reader": reader,
                       "shift_position": position, "assigned": reader is not None,
                       "submitted": bool(subs), "key": key, "input_issues": doc["issues"],
                       "first_open_utc": opens[0]["utc"] if opens else None,
                       "reopens": max(len(opens)-1, 0), "retrieved_ids": refs,
                       "lookup_target_calls": refs.count(key["target_item"]) if key else None,
                       "lookup_adjacent_calls": refs.count(key["adjacent_item"]) if key else None,
                       "event_lines": [e["event_line"] for e in stream], "costs": costs(stream),
                       "contents": doc["physical"].get(arm)}
                row["submitted_utc"] = subs[0]["utc"] if subs else None
                row["elapsed_open_to_submit_seconds"] = (
                    (datetime.fromisoformat(subs[0]["utc"]) -
                     datetime.fromisoformat(opens[0]["utc"])).total_seconds() if subs and opens else None)
                row["score"] = score(subs[0]["args"][1], key) if subs and key else None
                if subs:
                    row["submitted_payload"] = subs[0]["args"][1]
                row["unscored_reason"] = (None if row["score"] is not None else
                    "unassigned" if reader is None else "reference unavailable" if subs else
                    "opened without submission" if opens else "no accepted open or submission")
                ledger.append(row)
    return ledger


def aggregate(rows):
    scored = [r for r in rows if r["score"] is not None]
    content = [r["contents"] for r in rows if r["contents"] is not None]
    return {
        "expected_orders": len(rows), "assigned_orders": sum(r["assigned"] for r in rows),
        "opened_orders": sum(bool(r["first_open_utc"]) for r in rows),
        "submitted_orders": sum(r["submitted"] for r in rows),
        "scored_orders": len(scored), "unscored_orders": len(rows)-len(scored),
        "scores": {k: sum(r["score"][k] for r in scored) for k in SCORES + DIRECTIONS},
        "gold_ask_scored": sum(r["key"]["action"] == "ask" for r in scored),
        "gold_act_scored": sum(r["key"]["action"] == "act" for r in scored),
        "actual_service_costs": {k: sum(r["costs"][k] for r in rows) for k in costs([])},
        "orders_with_accepted_lookup": sum(bool(r["retrieved_ids"]) for r in rows),
        "reopens": sum(r["reopens"] for r in rows),
        "physical_view_count": len(content),
        "physical_totals": {k: sum(v[k] for v in content if v[k] is not None) for k in
                            ("target_row", "adjacent_row", "target_quote", "adjacent_quote",
                             "row_count", "quote_count", "view_chars", "view_bytes")},
        "labeled_physical_views": sum(v["target_row"] is not None for v in content),
        "physical_rows_by_status": dict(sorted(sum((Counter(v["rows_by_status"]) for v in content), Counter()).items())),
    }


def compare(ledger, cases, source):
    summaries, pair_ledger, gates = {}, [], {}
    for adapter in ADAPTERS:
        rows = [r for r in ledger if r["adapter"] == adapter]
        totals = {arm: aggregate([r for r in rows if r["arm"] == arm]) for arm in ARMS}
        pair_counts = {metric: Counter() for metric in SCORES}
        diffs, statuses = defaultdict(Counter), defaultdict(Counter)
        for case in cases:
            before, after = [r for r in rows if r["case"] == case]
            pair = {"case": case, "adapter": adapter, "content_change": source[case, adapter]["delta"]}
            if pair["content_change"] is not None:
                for name, count in pair["content_change"].items():
                    if name.endswith("_by_status"):
                        diffs[name].update(count)
                    if name in ("statuses_lost_entirely", "newly_represented_statuses"):
                        statuses[name].update(count)
            pair["score_comparison"] = {}
            for k in SCORES:
                if before["score"] is None or after["score"] is None:
                    result = "incomplete"
                else:
                    b, c = before["score"][k], after["score"][k]
                    result = ("both_correct" if b else "both_incorrect") if b == c else (
                        "candidate_win" if c else "candidate_loss")
                pair_counts[k][result] += 1
                pair["score_comparison"][k] = result
            pair["observed_lookup_cost_difference_candidate_minus_baseline"] = {
                k: after["costs"][k]-before["costs"][k] for k in
                ("lookup_all_calls", "lookup_all_bytes", "lookup_accepted_calls", "lookup_accepted_bytes")}
            pair_ledger.append(pair)
        totals["paired"] = {
            k: {**{label: c[label] for label in ("candidate_win", "candidate_loss",
                                                 "both_correct", "both_incorrect", "incomplete")},
                "ties": c["both_correct"] + c["both_incorrect"]} for k, c in pair_counts.items()}
        totals["physical_changes_by_status"] = {k: dict(sorted(v.items())) for k, v in sorted(diffs.items())}
        totals["changed_status_representation_workflows"] = {k: dict(sorted(v.items())) for k, v in sorted(statuses.items())}
        totals["physical_comparable_pairs"] = sum(source[case, adapter]["delta"] is not None for case in cases)
        base, cand = (totals[arm] for arm in ARMS)
        ready = bool(cases) and all(r["score"] is not None and not r["input_issues"] for r in rows)
        tests = {}
        if ready:
            tests["joint_did_not_decline"] = cand["scores"]["joint_exact"] >= base["scores"]["joint_exact"]
            for k in DIRECTIONS:
                tests[k + "_did_not_rise"] = cand["scores"][k] <= base["scores"][k]
            for k in ("lookup_all_calls", "lookup_all_bytes"):
                tests[k + "_declined"] = cand["actual_service_costs"][k] < base["actual_service_costs"][k]
        gates[adapter] = {"complete": ready, "criteria": tests,
                          "passes": all(tests.values()) if ready else None}
        summaries[adapter] = totals
    complete = all(g["complete"] for g in gates.values())
    return summaries, pair_ledger, {
        "adapters": gates, "fully_observed": complete,
        "supported_on_these_workflows": all(g["passes"] for g in gates.values()) if complete else None}


def run(root):
    allocation = read_json(root / "allocation.json")
    assignments = index_allocations(allocation)
    rendered = root / "rendered"
    cases = sorted({key[0] for key in assignments} |
                   {p.name for p in rendered.iterdir() if p.is_dir()})
    source, issues = load_inputs(root, cases)
    event_path = root / "evidence" / "events.jsonl"
    raw = event_path.read_bytes() if event_path.exists() else b""
    events = [json.loads(line) for line in raw.splitlines()]
    streams, terminal, audit = replay(allocation, source, events)
    ledger = cell_ledger(cases, source, assignments, streams)
    summary, pairs, gate = compare(ledger, cases, source)
    return {"schema_version": 1, "event_file_present": event_path.exists(),
            "events_sha256": hashlib.sha256(raw).hexdigest(), "verified_events": len(audit),
            "accepted_events": sum(e["accepted"] for e in audit),
            "rejected_events": sum(not e["accepted"] for e in audit),
            "post_shift_replies": len(terminal), "case_count": len(cases), "input_issues": issues,
            "units": {"scores": "counts per scored order; unscored entries are null",
                      "lookup_all": "all lookup attempts and delivered reply bytes, including rejections",
                      "sizes": "Unicode characters and UTF-8 bytes; opening packets include desk text",
                      "physical": "one complete rendered view per workflow, arm and adapter",
                      "elapsed": "server UTC interval including scheduling and tooling"},
            "summary": summary, "cheaper_handoff": gate, "pairs": pairs, "ledger": ledger}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--out", type=Path, help="output directory (default ROOT/evidence)")
    args = cli.parse_args()
    report = run(args.root)
    out = args.out or args.root / "evidence"
    out.mkdir(parents=True, exist_ok=True)
    (out / "scores.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    observed = sum(row["submitted"] for row in report["ledger"])
    print(f"Verified {report['verified_events']} replies; received {observed}/{len(report['ledger'])} orders.")
    if report["input_issues"]:
        print(f"Preserved {len(report['input_issues'])} adapter input issues in scores.json.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
