"""Allocate every supplied case to all four conditions without duplicate cases per reader."""
import json
import random
from pathlib import Path
import sys
BASE=Path(__file__).resolve().parent
cases=sorted(p.name for p in Path(sys.argv[1]).iterdir() if p.is_dir() and (p/"record.json").exists())
rng=random.Random(771054)
rng.shuffle(cases)
panels=[[] for _ in range(4)]
for n,case in enumerate(cases):
    # Complementary adapters for this workflow, in independent panels with different readers.
    panels[n%4].append(dict(case=case,adapter="Claude"))
    panels[(n+2+(n//4)%2)%4].append(dict(case=case,adapter="Codex"))
for panel in panels:
    rng.shuffle(panel)
    assert len(set(i["case"] for i in panel))==len(panel)
readers=["cedar","rill","lumen","brook","harbor","maple","glen","river"]
rng.shuffle(readers)
allocation={readers[2*p+i]:dict(arm=arm,orders=panels[p]) for p in range(4) for i,arm in enumerate(("baseline","candidate"))}
assert len(cases)*4==sum(len(v["orders"]) for v in allocation.values())
(BASE/"allocation.json").write_text(json.dumps(allocation,indent=2)+"\n")
