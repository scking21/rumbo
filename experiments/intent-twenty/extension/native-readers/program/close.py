"""Hash inputs, prompts, raw responses and source program before opening gold."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--deadline", action="store_true")
args = parser.parse_args()
sealer = root / "receipts/PREDICTIONS_CLOSED.json"
if sealer.exists():
    raise SystemExit("Already closed")
plan = json.loads((root / "registration/plan.json").read_text())
counts = {}
for row in plan:
    desk = root / "desks" / row["desk"]
    events = [json.loads(line) for line in (desk / "events.jsonl").read_text().splitlines()]
    decisions = [e for e in events if e["kind"] == "submit" and e["status"] == "accepted"]
    expected = json.loads((desk / "queue.json").read_text())
    assert [e["id"] for e in decisions] == expected[:len(decisions)]
    counts[row["desk"]] = len(decisions)
if not args.deadline and any(value != 6 for value in counts.values()):
    raise SystemExit("Not complete")
files = sorted(path for folder in ["registration", "input", "desks", "program", "receipts"] for path in (root / folder).rglob("*") if path.is_file() and "__pycache__" not in path.parts)
hashes = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
receipt = {"closed_utc": datetime.now(timezone.utc).isoformat(), "counts": counts,
           "deadline_closure": args.deadline, "sha256": hashes}
with sealer.open("x") as out:
    json.dump(receipt, out, indent=2, sort_keys=True)
    out.write("\n")
print("Closed", sum(counts.values()), "accepted decisions across", len(counts), "desks")
