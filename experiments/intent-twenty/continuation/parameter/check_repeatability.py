"""Rerun every case from the frozen archive and compare complete decision packets."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import replay


def compare(original, repeated):
    def semantic_packets(directory):
        rows = [{k:r[k] for k in ("suite","case","surface","arm","packet")} for r in replay.read(directory/"packets.json")]
        return sorted(rows,key=lambda r:(r["suite"],r["case"],r["surface"],r["arm"]))
    first,second = semantic_packets(original),semantic_packets(repeated)
    assert first == second
    prior,rebuild = replay.read(original/"summary.json"),replay.read(repeated/"summary.json")
    assert prior == rebuild
    assert replay.read(original/"judgments.json") == replay.read(repeated/"judgments.json")
    payload=json.dumps(first,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
    return {"same_complete_packets":len(first),"canonical_packet_sha256":hashlib.sha256(payload).hexdigest(),
            "same_three_package_fingerprints":True,"same_judgments_and_summary":True,
            "timing_fields_excluded":True}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--original",type=Path,default=replay.HERE/"evidence")
    p.add_argument("--data",type=Path,default=replay.HERE/"holdout")
    p.add_argument("--workers",type=int,default=3)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="rumbo-parameter-repeat-") as temp:
        dest=Path(temp)
        replay.run(a.data,dest,a.workers,True)
        report=compare(a.original,dest)
    replay.prior.write(a.out,report)
    print(json.dumps(report,indent=2))
