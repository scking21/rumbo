"""Normalize first responses in temporary files and reuse the frozen endpoint grader."""
import argparse
import hashlib
import importlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from normalize_v2 import normalize_directory,read_roster


def run(modal,source,receipts=None):
    modal=modal.resolve()
    sys.path.insert(0,str(modal))
    frozen=importlib.import_module("replay")
    build=importlib.import_module("build")
    roster=read_roster(modal/"sample.json")
    if receipts is None:
        receipts=modal/"first"
        seal=json.loads((modal/"closure.json").read_bytes())
        for desk,want in seal["public_sha256"].items():
            raw=(receipts/(desk+".jsonl")).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=want:
                raise ValueError("Original sealed receipt digest mismatch")
            if seal["sanitization"][desk]=="verbatim" and want!=seal["first_sha256"][desk]:
                raise ValueError("Original raw receipt digest mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        freeze=json.loads((modal/"freeze.json").read_bytes())
        for name in ["freeze.json",*freeze["files"]]:
            shutil.copyfile(modal/name,root/name)
        hashes,audit=normalize_directory(roster,receipts,root/"first")
        # This describes temporary normalized bytes, separately from each original raw hash.
        derived={"public_sha256":hashes,"first_sha256":{},"sanitization":{d:"normalized-v2" for d in hashes}}
        (root/"closure.json").write_text(json.dumps(derived))
        result=frozen.grade(source,root)
    return result,audit,build.rendered(result)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("--modal",type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument("--receipts",type=Path)
    p.add_argument("--audit",type=Path)
    p.add_argument("--results",type=Path)
    a=p.parse_args()
    result,audit,raw=run(a.modal,a.source,a.receipts)
    if a.receipts is None and raw!=(a.modal/"results.json").read_bytes():
        raise ValueError("Historical result did not reproduce")
    for path,data in ((a.audit,(json.dumps(audit,indent=2)+"\n").encode()),(a.results,raw)):
        if path is not None:
            with path.open("xb") as out:
                out.write(data)
    print(json.dumps({"metrics":result["metrics"],"paired":result["paired_counts"],
                      "diagnostics":sum(len(i["issues"]) for i in audit.values())}))
