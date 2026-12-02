"""Atomic interpreter for the registered mock plan contract. No inference or repair."""

import datetime
import json
from copy import deepcopy

FIELDS = ("owner", "due", "checkpoint", "status")
STATUSES = ("active", "paused", "done", "replaced", "cancelled")
BUDGET = 1600


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def validated(plan, catalog, owners):
    check(isinstance(plan, dict) and set(plan) == {"rows", "next"}, "expected rows and next")
    check(isinstance(plan["rows"], list), "rows must be a list")
    ids = {}
    for row in plan["rows"]:
        check(isinstance(row, list) and len(row) == 5, "expected five fields in a row")
        ident, owner, due, checkpoint, status = row
        check(isinstance(ident, str) and ident in catalog and ident not in ids, "invalid or duplicate task ID")
        check(owner in owners and status in STATUSES, "unknown owner or status")
        for day in (due, checkpoint):
            if day is not None:
                check(isinstance(day, str) and datetime.date.fromisoformat(day).isoformat() == day, "invalid date")
        ids[ident] = status
    nxt = plan["next"]
    check(isinstance(nxt, str) and (nxt in ("WAIT", "STOP") or ids.get(nxt) == "active"), "invalid next action")
    return {"rows": sorted(deepcopy(plan["rows"]), key=lambda r: r[0]), "next": nxt}


def patched(original, patch):
    check(isinstance(patch, dict) and set(patch) <= {"set", "add", "remove", "next"}, "unknown patch field")
    for field in ("add", "set", "remove"):
        check(isinstance(patch.get(field, []), list), "expected operation list")
    rows = {r[0]: list(r) for r in original["rows"]}
    additions = patch.get("add", [])
    removed = patch.get("remove", [])
    check(all(isinstance(t, str) for t in removed) and len(set(removed)) == len(removed) and set(removed) <= rows.keys(), "invalid removal")
    inserted = set()
    for row in additions:
        check(isinstance(row, list) and len(row) == 5 and isinstance(row[0], str), "invalid addition")
        ident = row[0]
        check(ident not in rows, "added existing or duplicated ID")
        inserted.add(ident)
        rows[ident] = list(row)
    for ident in removed:
        del rows[ident]
    cells = set()
    for change in patch.get("set", []):
        check(isinstance(change, list) and len(change) == 3, "invalid set operation")
        ident, field, value = change
        check(isinstance(ident, str) and ident in rows and ident not in inserted and field in FIELDS, "set needs an existing field")
        check((ident, field) not in cells, "duplicate cell change")
        cells.add((ident, field))
        rows[ident][1 + FIELDS.index(field)] = value
    return {"rows": list(rows.values()), "next": patch.get("next", original["next"])}


def execute(mode, original, proposal, catalog, owners):
    size = len(compact(proposal))
    try:
        check(size <= BUDGET, "proposal exceeds compact-byte budget")
        final = proposal if mode == "full" else patched(original, proposal)
        final = validated(final, catalog, owners)
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        return {"accepted": False, "reason": str(error), "bytes": size, "state": deepcopy(original)}
    return {"accepted": True, "reason": None, "bytes": size, "state": final}
