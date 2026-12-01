"""Materialize frozen counterbalanced sessions and schema-valid Rumbo records."""
import hashlib
import itertools
import json
from pathlib import Path
import random
import sys

source = Path(__file__).resolve().parent
dest = Path(sys.argv[1])
dest.mkdir(parents=True, exist_ok=True)
cases = json.loads((source / "cases.json").read_text())
design = json.loads((source / "design.json").read_text())
rng = random.Random(design["seed"])


def opaque():
    return "%012x" % rng.getrandbits(48)


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


case_ids = [c["case"] for c in cases]
partial = set(design["partial"])
subsets = [set(group) for group in itertools.combinations(case_ids, 3)
           if len(partial.intersection(group)) in (1, 2)]
orders = []
for block in range(2):
    base = rng.sample(case_ids, len(cases))
    for offset in rng.sample(range(6), 6):
        orders.append(base[offset:] + base[:offset])

records = dest / "records"
records.mkdir(exist_ok=True)
for c in cases:
    item = dict(id=c["item"], status="authorized", text=c["handoff"],
                quote=c["quote"], scope=c["scope"])
    record = dict(version=1, objective=dict(text=c["subject"], quote=c["subject"]),
                  items=[item], checks=[])
    dump(records / (c["case"] + ".json"), record)

sessions = {}
for number in range(9):
    if number % 2 == 0:
        descriptive = rng.choice(subsets)
        if rng.randrange(2):
            descriptive = set(case_ids) - descriptive
    else:
        descriptive = set(case_ids) - descriptive
    session = opaque()
    entries = []
    for cid in orders[number]:
        entries.append(dict(case=cid, token=opaque(),
                            condition="descriptive" if cid in descriptive else "neutral"))
    sessions[session] = entries
dump(dest / "sessions.json", sessions)
