"""Apply the complete narrow-veto patch and run the original compatibility suites."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
from replay_transfer import HERE,base

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as t:
        tree=Path(t)/"repo"
        base.prior.checkout(a.repo.resolve(),tree)
        patch=HERE/"veto.patch"
        base.prior.cmd(["git","apply","--check",patch],cwd=tree)
        base.prior.cmd(["git","apply",patch],cwd=tree)
        results=[]
        for f in ("rumbo/tests/test_intent_lookup.py","tests/test_codex_commitments.py","tests/test_handoff_receipt.py"):
            fp=Path(f)
            proc=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(fp.parent),"-p",fp.name],cwd=tree,capture_output=True,text=True)
            results.append({"file":f,"rc":proc.returncode,"stdout":proc.stdout,"stderr":proc.stderr})
        base.prior.write(a.out,{"pin":base.prior.PIN,"patch_sha256":base.digest_file(patch),"runtime_sha256":base.digest_file(tree/"rumbo/scripts/record.py"),"tests":results})
    print([(r["file"],r["rc"]) for r in results])
    raise SystemExit(any(r["rc"] for r in results))
