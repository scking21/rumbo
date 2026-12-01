"""Use the first trial's independent raw-event reader to audit the subsequent trial."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"audit"))
import replicate as audit


def index(path):
    return audit.unique_index(json.loads(path.read_bytes()))


def run():
    audit.ARMS=("v2","broad","parameter","veto")
    audit.ROOT=HERE
    paths={"new_transfer":HERE/"holdout2","first_challenge_after_design":HERE.parent/"holdout","historical":HERE.parent/"frozen/known"}
    cases={s:index(p/"cases.json") for s,p in paths.items()}
    gold={s:index(p/"gold.json") for s,p in paths.items()}
    runs,parity=audit.read_runs(cases)
    assert not parity["packet_mismatches"] and not parity["argv_rc_stderr_stdout_mismatches"]
    results={}
    for s,cohort in cases.items():
        block={}
        for arm in audit.ARMS:
            rows=[audit.check(c,gold[s][k],runs[s,k,arm,"Claude"],arm) for k,c in cohort.items()]
            block[arm]=audit.summarize(rows)
        results[s]=block
    old={("first_challenge_after_design" if r["suite"]=="hidden" else "historical",r["case"],r["arm"],r["surface"]):r["packet"] for r in json.loads((HERE.parent/"evidence/packets.json").read_bytes())}
    assert all(runs[k]==p for k,p in old.items())
    return {"previous_arm_case_surface_packets_identical":len(old),"raw_parity":parity,"suites":results}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.write_text(json.dumps(run(),indent=2)+"\n")
