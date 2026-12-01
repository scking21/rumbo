"""Ancillary compatibility check; requires a local Git clone containing the pin."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import replay

TESTS = ("rumbo/tests/test_intent_lookup.py", "tests/test_codex_commitments.py", "tests/test_handoff_receipt.py")


def run(repo):
    with tempfile.TemporaryDirectory(prefix="rumbo-param-compat-") as temp:
        tree = Path(temp)/"repo"
        replay.prior.checkout(repo,tree)
        replay.prior.cmd(["git","apply","--check",replay.HERE/"parameter.patch"],cwd=tree)
        replay.prior.cmd(["git","apply",replay.HERE/"parameter.patch"],cwd=tree)
        hashes = {path:replay.digest_file(tree/path) for path in ("rumbo/scripts/record.py","openai-plugin/rumbo/scripts/commitments.py")}
        results=[]
        for path in TESTS:
            p=Path(path)
            tested=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(p.parent),"-p",p.name],cwd=tree,text=True,capture_output=True)
            results.append({"path":path,"returncode":tested.returncode,"stdout":tested.stdout,"stderr":tested.stderr})
    return {"pin":replay.prior.PIN,"patch_sha256":replay.digest_file(replay.HERE/"parameter.patch"),"patched_sources":hashes,"tests":results}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    report=run(args.repo.resolve())
    replay.prior.write(args.out,report)
    print(json.dumps(report,indent=2))
    raise SystemExit(any(r["returncode"] for r in report["tests"]))
