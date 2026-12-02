"""Statically score the blinded answers using the first study's independent verifier."""
import argparse
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"audit"))
import replicate


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    load=lambda path:replicate.unique_index(json.loads(path.read_bytes()))
    cases=load(HERE.parent/"holdout2/cases.json")
    gold=load(HERE.parent/"holdout2/gold.json")
    predicted=load(HERE/"predictions.json")
    assert set(cases)==set(gold)==set(predicted)
    rows=[replicate.check(case,gold[k],predicted[k],"semantic") for k,case in cases.items()]
    args.out.write_text(json.dumps(replicate.summarize(rows),indent=2)+"\n")
