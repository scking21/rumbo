"""Check the six masked first submissions, then compare them with the frozen references."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
HASHES={
"01_units":"22225a5f60f1f03f2468607ff221e60a2350a5edc623c60b9e7f02a747dcea59",
"02_topk":"28dd8e394b62a366811e2ad7989036cdbf8d9c8880af13ff16813b920d290b19",
"04_alignment":"c69200aac52b08266121efcaf296d320fccf685c2d39cba7d0bdb6e0f992d96d",
"08_rounding":"9e4e6cb3e257505a6764d306d0b95a3d12e21798cbce72068c554e22ed8606a2",
"13_conditions":"0a5c800000a926548f00e69bf22f2bf1c6b544ce25d956154815e8d798bf5036",
"18_versions":"84f0c637f8472bc74c3d6921c9c0ef261e0a37d113a54ecb2e32806614b578e4"}


def run():
    keys={r["token"]:r for r in map(json.loads,(HERE/"predictions.jsonl").read_text().splitlines())}
    rows=[]
    for lane,digest in HASHES.items():
        data=(HERE/"reader-returns"/(lane+".jsonl")).read_bytes()
        assert hashlib.sha256(data).hexdigest()==digest
        answers=[json.loads(line) for line in data.splitlines()]
        packet=json.loads((HERE/"reader-packets"/(lane+".json")).read_text())
        assert [x["token"] for x in answers]==[x["token"] for x in packet["new_requests"]]
        assert len(answers)==8
        for a in answers:
            gold=keys[a["token"]]
            correct=json.dumps(a["answer"],sort_keys=True)==json.dumps(gold["gold"],sort_keys=True)
            rows.append(dict(lane=lane,token=a["token"],review=gold["semantic_review"],exact=correct,
                             expected=gold["gold"],observed=a["answer"]))
    counts=defaultdict(Counter)
    for r in rows:
        for key in (r["review"],r["review"]+"_"+r["lane"]):
            counts[key]["total"]+=1;counts[key]["correct"]+=r["exact"]
    return rows,dict(counts)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--write",action="store_true");a=p.parse_args()
    rows,counts=run()
    outputs={"native-trials.jsonl":"".join(json.dumps(r,sort_keys=True)+"\n" for r in rows),
             "native-summary.json":json.dumps(counts,indent=2,sort_keys=True)+"\n"}
    for name,data in outputs.items():
        if a.write:(HERE/name).write_text(data)
        elif data!=(HERE/name).read_text():raise SystemExit("Mismatch in "+name)
    print(counts["equivalent"],counts["uncertain"])
