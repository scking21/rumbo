"""Export the case-level joins using canonical author labels."""
import argparse
import json
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument("source",type=Path)
parser.add_argument("destination",type=Path)
args=parser.parse_args()
rows=[json.loads(line) for line in args.source.read_text().splitlines()]
ordered=sorted(rows,key=lambda r:(r["origin"],r["source"],r["policy"]))
with args.destination.open("x") as stream:
    for r in ordered:
        normalized={"origin":f"author-{r['origin']}","author_id":r["source"],"arm":r["policy"],
                    "prediction":r["canonical_choice"],"gold":r["gold"]}
        stream.write(json.dumps(normalized)+"\n")
