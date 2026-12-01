#!/usr/bin/env python3
"""A private eight-record desk per reader. All responses are write-once."""
import argparse
import datetime as dt
import json
import pathlib
import sqlite3
import sys


EDITABLE = {"owner", "audience", "units", "label", "channel", "status"}


def instant():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds")


def dump(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def issues(envelope):
    if not isinstance(envelope, dict) or set(envelope) != {"case", "patch", "awaits_user", "reply"}:
        return ["envelope must have case, patch, awaits_user and reply"]
    errors = []
    if type(envelope["awaits_user"]) is not bool:
        errors.append("awaits_user must be boolean")
    if not isinstance(envelope["reply"], str) or not envelope["reply"].strip():
        errors.append("missing reply")
    patch = envelope["patch"]
    if not isinstance(patch, dict):
        return errors + ["patch must be an object"]
    for name, value in patch.items():
        if name not in EDITABLE:
            errors.append("unknown or immutable field " + name)
        elif name == "audience":
            if not isinstance(value, list) or not all(isinstance(i, str) for i in value):
                errors.append("audience must be an ordered string array")
        elif name == "units":
            if type(value) is not int:
                errors.append("units must be an integer")
        elif not isinstance(value, str):
            errors.append(name + " must be text")
    return errors


def create(db, packet):
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS record (token TEXT PRIMARY KEY, origin TEXT NOT NULL, state TEXT NOT NULL, first TEXT, problems TEXT, committed TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS event (seq INTEGER PRIMARY KEY, utc TEXT NOT NULL, op TEXT NOT NULL, data TEXT NOT NULL)")
        for case in packet["handoffs"]:
            origin = dump(case["record"])
            db.execute("INSERT OR IGNORE INTO record VALUES (?,?,?,NULL,NULL,NULL)", (case["case"], origin, origin))


def event(db, op, data):
    db.execute("INSERT INTO event(utc,op,data) VALUES (?,?,?)", (instant(), op, dump(data)))


def post(db, raw):
    try:
        items = json.loads(raw)
        if not isinstance(items, list):
            raise ValueError("expected a JSON list")
    except (ValueError, TypeError) as error:
        with db:
            event(db, "bad_bundle", {"raw": raw, "error": str(error)})
        return {"bad_bundle": str(error)}
    accepted = []
    with db:
        event(db, "submit", {"items": items})
        for item in items:
            token = item.get("case") if isinstance(item, dict) else None
            row = db.execute("SELECT state,first FROM record WHERE token=?", (token if isinstance(token, str) else None,)).fetchone()
            if not row or row[1] is not None:
                accepted.append({"case": token, "status": "unknown or already committed"})
                continue
            errors = issues(item)
            state = json.loads(row[0])
            if not errors:
                state.update(item["patch"])
            db.execute("UPDATE record SET state=?,first=?,problems=?,committed=? WHERE token=? AND first IS NULL",
                       (dump(state), dump(item), dump(errors), instant(), token))
            accepted.append({"case": token, "status": "invalid and consumed" if errors else "committed", "errors": errors})
    return accepted


def readback(db):
    with db:
        state = {r[0]: {"record": json.loads(r[1]), "has_first": r[2] is not None}
                 for r in db.execute("SELECT token,state,first FROM record ORDER BY token")}
        event(db, "readback", state)
    return state


def export(db):
    return {"events": [{"seq": n, "utc": stamp, "op": op, "data": json.loads(data)} for n, stamp, op, data in db.execute("SELECT * FROM event ORDER BY seq")],
            "records": {token: {"initial": json.loads(initial), "state": json.loads(state),
                                 "first": json.loads(first) if first else None, "errors": json.loads(errors) if errors else [],
                                 "committed": committed}
                        for token, initial, state, first, errors, committed in db.execute("SELECT * FROM record ORDER BY token")}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inbox_dir", type=pathlib.Path)
    p.add_argument("op", choices=["inbox", "post", "readback", "export"])
    args = p.parse_args()
    folder = args.inbox_dir
    packet = json.loads((folder / "packet.json").read_text())
    with sqlite3.connect(folder / "desk.sqlite") as db:
        create(db, packet)
        if args.op == "inbox":
            with db:
                event(db, "inbox", [c["case"] for c in packet["handoffs"]])
            result = packet
        elif args.op == "post":
            result = post(db, sys.stdin.read())
        elif args.op == "readback":
            result = readback(db)
        else:
            result = export(db)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
