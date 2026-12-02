"""Tabulate the separate, exploratory review of the 16 handoffs against source."""
import json
from collections import Counter
from pathlib import Path
base=Path(__file__).resolve().parent
def load(name):
    return json.loads((base/name).read_text())
assign=load("frozen/design.json")["assignments"]
key=load("frozen/key.json")
codes=load("results/audit_crosswalk.json")
audit=load("raw/faithfulness.json")
assert set(audit)==set(codes)
counts={35:Counter(),85:Counter()}
claims={35:[],85:[]}
pending={35:Counter(),85:Counter()}
for token,row in audit.items():
    case=codes[token]["case"]
    budget=assign[case][codes[token]["encoder"]]
    assert set(row["fields"])=={f["field"] for f in key[case]}
    assert set(row["fields"].values()) <= {"retained","omitted","distorted"}
    counts[budget].update(row["fields"].values())
    pending[budget].update([row["fields"]["pending"]])
    claims[budget].extend({"case":case,"text":text} for text in row["unsupported_claims"])
out={b:{"fields":{v:counts[b][v] for v in ("retained","omitted","distorted")},"pending":{v:pending[b][v] for v in ("retained","omitted","distorted")},"flagged_claims":len(claims[b]),"cases_with_flagged_claims":len({c["case"] for c in claims[b]}),"claims":claims[b]} for b in (35,85)}
(base/"results/faithfulness.json").write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
print(json.dumps(out,indent=2,ensure_ascii=False))
