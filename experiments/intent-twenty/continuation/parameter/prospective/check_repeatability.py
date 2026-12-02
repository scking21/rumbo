"""Repeat all four builds and all 92 cases; compare receipt payloads excluding time."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from replay_transfer import HERE,base,run


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=4)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="rumbo-veto-repeat-") as t:
        dest=Path(t)
        run(dest,a.workers)
        orig=HERE/"evidence"
        def fixed(name):
            return [{k:r[k] for k in ("suite","case","surface","arm","packet")} for r in base.read(name/"packets.json")]
        first,second=fixed(orig),fixed(dest)
        assert first==second and base.read(orig/"summary.json")==base.read(dest/"summary.json")
        assert base.read(orig/"judgments.json")==base.read(dest/"judgments.json")
        raw=json.dumps(first,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
        base.prior.write(a.out,{"equal_packets":len(first),"packet_sha256":hashlib.sha256(raw).hexdigest(),"all_four_package_fingerprints_equal":True,"all_scores_identical":True})
