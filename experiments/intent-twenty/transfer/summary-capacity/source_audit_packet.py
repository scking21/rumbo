"""Build the exploratory source-faithfulness audit. Explicit arm labels are masked."""
import json
import random
from pathlib import Path

base=Path(__file__).resolve().parent
def load(name):
    return json.loads((base/name).read_text())
sources={x["case"]:x["notes"] for x in load("frozen/sources.json")}
key=load("frozen/key.json")
records=[]
for encoder in ("E1","E2"):
    for case, handoff in load(f"raw/{encoder}.json").items():
        records.append((case,encoder,{"notes":sources[case],"handoff":handoff,"details":[{"field":r["field"],"question":r["question"],"gold":r["gold"]} for r in key[case]]}))
random.Random(9260741).shuffle(records)
packet=[]
cross={}
for idx,(case,encoder,record) in enumerate(records,1):
    token=f"S{idx:02}"
    cross[token]={"case":case,"encoder":encoder}
    packet.append({"token":token,**record})
for path,data in [("packets/faithfulness.json",packet),("results/audit_crosswalk.json",cross)]:
    (base/path).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
