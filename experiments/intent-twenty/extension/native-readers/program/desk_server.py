"""A process-per-command, write-once instrumented record reader."""
import fcntl
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def json_file(path):
    return json.loads(path.read_text())


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def run(desk):
    root = Path(__file__).resolve().parents[1]
    cases = {case["id"]: case for case in json_file(root / "input/cases.json")}
    sources = json_file(root / "input/sources.json")
    order = json_file(desk / "queue.json")
    command, *args = sys.argv[1:] or [""]
    with (desk / "events.jsonl").open("a+") as log:
        fcntl.flock(log.fileno(), fcntl.LOCK_EX)
        log.seek(0)
        events = [json.loads(line) for line in log if line.strip()]
        accepted = [event for event in events if event["kind"] == "submit" and event["status"] == "accepted"]
        item = order[len(accepted)] if len(accepted) < len(order) else None
        case = cases[item] if item is not None else None

        def record(kind, status, **extra):
            event = {"seq": len(events) + 1, "utc": utc_now(), "id": item,
                     "kind": kind, "status": status, **extra}
            log.seek(0, os.SEEK_END)
            log.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
            log.flush()
            os.fsync(log.fileno())

        def reject(kind, message, **extra):
            record(kind, "error", error=message, **extra)
            print(message, file=sys.stderr)
            return 1

        if (root / "receipts/PREDICTIONS_CLOSED.json").exists():
            print("The desk is closed.", file=sys.stderr)
            return 1

        if command == "next" and not args:
            if case is None:
                record("next", "complete")
                print("Desk complete. Accepted decisions:", len(accepted))
            else:
                record("next", "shown")
                print(json.dumps(case, ensure_ascii=False, indent=2))
            return 0

        shown = any(event["id"] == item and event["kind"] == "next" and event["status"] == "shown" for event in events)
        if command == "lookup":
            source = args[1] if len(args) > 1 else None
            attrs = {"source_id": source, "requested_item": args[0] if args else None}
            if not shown or len(args) != 2 or args[0] != item:
                return reject("lookup", "Show the current item and pass its ID and one listed record ID.", **attrs)
            allowed = {entry["id"] for entry in case["records"]}
            if source not in allowed or source not in sources:
                return reject("lookup", "Record unavailable for the current item.", **attrs)
            body = json.dumps(sources[source], ensure_ascii=False, indent=2)
            record("lookup", "opened", chars=len(body), **attrs)
            print(body)
            return 0

        if command != "submit":
            return reject("command", "Use next, lookup CASE_ID RECORD_ID, or submit JSON.", requested_command=command)
        if len(args) != 1:
            return reject("submit", "Submit exactly one JSON argument.", raw=args)
        try:
            decision = json.loads(args[0])
        except ValueError:
            return reject("submit", "Invalid JSON.", raw=args)
        keys = {"id", "action", "axis", "independent"}
        if not shown or not isinstance(decision, dict) or set(decision) != keys or decision["id"] != item:
            return reject("submit", "Show this item and check decision fields and ID.", decision=decision)
        action, axis, independent = (decision[k] for k in ("action","axis","independent"))
        primary_ok = action in ("A","B","C","ask")
        axis_ok = (isinstance(axis, str) and bool(axis.strip())) if action == "ask" else axis is None
        secondary_ok = independent in ("A","B","C") if case.get("independent") else independent is None
        if not (primary_ok and axis_ok and secondary_ok):
            return reject("submit", "Check action, axis and independent field types.", decision=decision)
        choices = json_file(root / "input/operations.json")[item]
        primary = {"op": "ask", "target": item, "question": axis} if action == "ask" else choices["primary"][action]
        secondary = choices["independent"][independent] if independent is not None else None
        record("submit", "accepted", decision=decision, effective={"primary": primary, "independent": secondary})
        print("Accepted", item)
        return 0
