"""Construct two disjoint unlabelled desks from public data and the frozen split salt."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json

def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()

def allocate(rows):
    pairs = defaultdict(list)
    for row in rows:
        pairs[row["pair"]].append(row)
    sorted_pairs = sorted(pairs, key=lambda pair:digest("sa-desk-v1"+str(pair)))
    assignments = {"one":[], "two":[]}
    for index, pair in enumerate(sorted_pairs):
        a,b = sorted(pairs[pair], key=lambda row:row["member"])
        for group,row in zip(assignments, (b,a) if index%2 else (a,b)):
            token=digest("sa-row-v1"+str(row["id"]))[:12]
            clean={k:row[k] for k in ("owner","project","question","notes")}
            assignments[group].append((token, row["id"], clean))
    for group in assignments:
        assignments[group].sort(key=lambda t:digest("sa-order-v1"+t[0]))
    return assignments

if __name__=="__main__":
    root=Path(__file__).resolve().parent
    rows=[json.loads(line) for line in (root/"cases.jsonl").read_text().splitlines()]
    desks=allocate(rows)
    out=root.parent/"desk"
    out.mkdir(exist_ok=True)
    for group,items in desks.items():
        (out/(group+".jsonl")).write_text("".join(json.dumps({"token":token,**row})+"\n" for token,_,row in items))
    print({group:len(items) for group,items in desks.items()})
