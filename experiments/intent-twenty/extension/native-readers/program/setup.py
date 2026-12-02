"""Snapshot public holdout and prepare logically isolated desk queues."""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("public", type=Path)
args = parser.parse_args()
base = ROOT / "input"
base.mkdir(exist_ok=False)
for name in ["cases.json", "sources.json", "blocks.json", "operations.json"]:
    shutil.copyfile(args.public / name, base / name)
cases = json.loads((base / "cases.json").read_text())
sources = json.loads((base / "sources.json").read_text())
operations = json.loads((base / "operations.json").read_text())
blocks = json.loads((base / "blocks.json").read_text())["blocks"]
ids = [case["id"] for case in cases]
assert len(set(ids)) == len(ids) == 24
assert len(blocks) == 4 and all(len(block) == 6 for block in blocks)
assert sorted(ids) == sorted(item for block in blocks for item in block)
for case in cases:
    for side in ("primary", "independent"):
        assert set(operations[case["id"]][side]) == set("ABC")
        assert all({"op","target","field","value"} <= set(op) for op in operations[case["id"]][side].values())
    assert set(case["options"]) == set("ABC")
    assert set(case["independent"]["options"]) == set("ABC")
    assert all(record["id"] in sources for record in case["records"])
shared = (ROOT / "registration/shared.md").read_text()
plan = json.loads((ROOT / "registration/plan.json").read_text())
for row in plan:
    desk = ROOT / "desks" / row["desk"]
    desk.mkdir()
    policy = (ROOT / f'registration/policy_{row["policy"]}.txt').read_text()
    (desk / "instructions.md").write_text(shared + "\n" + policy)
    order = blocks[row["block"]]
    if row["order"] == "reverse":
        order = order[::-1]
    (desk / "queue.json").write_text(json.dumps(order) + "\n")
    (desk / "events.jsonl").touch()
    (desk / "desk.py").write_text("""from pathlib import Path
import sys
desk = Path(__file__).resolve().parent
sys.path.insert(0, str(desk.parents[1] / 'program'))
from desk_server import run
raise SystemExit(run(desk))
""")
print("Prepared 8 desks for 24 distinct tasks; each task occurs once per policy.")
