#!/usr/bin/env python3
"""Check first-write locking, atomic invalid patches, field protections and later state."""
import json
import sqlite3
from desk import create, dump, export, post, readback
from replay import score_case

origin = {"id": "demo", "owner": "El", "audience": ["Jo"], "units": 1,
          "channel": "paper", "label": "cards", "status": "open"}
db = sqlite3.connect(":memory:")
create(db, {"handoffs": [{"case": slot, "record": origin} for slot in ["x", "y", "z"]]})
def item(case, patch):
    return {"case": case, "patch": patch, "awaits_user": False, "reply": "Handled."}
post(db, dump([item("x", {"units": 4}), item("y", {"units": True, "label": "red"}), item("z", {"owner": "El"})]))
post(db, dump([item("x", {"units": 7}), item("y", {"units": 4})]))
snapshot = readback(db)
raw = export(db)["records"]
assert snapshot["x"]["record"]["units"] == 4
assert snapshot["y"]["record"] == origin
assert raw["y"]["first"]["patch"]["units"] is True and raw["y"]["errors"]
metrics = score_case({"initial": origin, "expected": {}}, raw["z"]["first"], snapshot["z"]["record"])
assert metrics["readback_exact"] and not metrics["exact"] and metrics["extra_write_fields"] == 1
assert metrics["collateral_changed"] == 0
metrics = score_case({"initial": origin, "expected": {"units": 4}}, raw["x"]["first"], snapshot["x"]["record"])
assert metrics["exact"] and metrics["protected_unchanged"] == 5
assert not score_case({"initial": origin, "expected": {"units": 4}}, raw["x"]["first"], None)["exact"]
print("Simulator and scorer contract checks passed.")
