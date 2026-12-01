"""Run the original lookup, adapter and receipt tests on the second patch."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from replay import HERE, PIN, checkout, cmd, digest, write


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    results=[]
    patch=HERE/"followup/candidate.patch"
    with tempfile.TemporaryDirectory(prefix="rumbo-v2-upstream-") as t:
        tree=Path(t)/"checkout"
        checkout(a.repo.resolve(),tree)
        cmd(["git","apply","--check",patch],cwd=tree)
        cmd(["git","apply",patch],cwd=tree)
        for test in ("rumbo/tests/test_intent_lookup.py","tests/test_codex_commitments.py","tests/test_handoff_receipt.py"):
            start=time.perf_counter_ns()
            rc=subprocess.run([sys.executable,"-m","unittest","discover","-s",str(Path(test).parent),"-p",Path(test).name],
                               cwd=tree,text=True,capture_output=True)
            results.append({"file":test,"rc":rc.returncode,"output":rc.stdout+rc.stderr,
                            "wall_ns":time.perf_counter_ns()-start})
    write(a.out,{"pin":PIN,"patch_sha256":digest(patch.read_bytes()),"tests":results})
    print([(r["file"],r["rc"]) for r in results])
    raise SystemExit(any(r["rc"] for r in results))
