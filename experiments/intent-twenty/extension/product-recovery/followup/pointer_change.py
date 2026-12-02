"""Check what a bounded pointer means if another writer changes the item before expansion."""
import argparse
import io
import json
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from replay import Calls, HERE, PIN, checkout, cmd, digest, helpers, stage, write


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    case=next(c for c in json.loads((HERE/"dev/cases.json").read_bytes()) if c["id"]=="budget")
    captures=[]
    with tempfile.TemporaryDirectory(prefix="rumbo-source-pointer-") as tmp:
        base=Path(tmp)
        root=base/"source"
        checkout(a.repo.resolve(),root)
        cmd(["git","apply",HERE/"followup/candidate.patch"],cwd=root)
        progs,_=helpers(root,base/"dist")
        for surface,helper in progs.items():
            project=base/surface
            calls=Calls(project,helper,io.StringIO(),case["id"],surface,"v2")
            info=stage(case,calls,True)
            query=("--question",case["question"],"--focus",case["focus"],"--scope",case["scope"],
                   "--source-turns","turns.jsonl","--max-chars","1500")
            original,=calls.rows(*query)
            pointer,=original["evidence"]
            assert original["action"]=="report" and pointer["--item"]=="X"
            old=case["record"]["items"][0]["quote"]
            record=project/".rumbo/record.json"
            changed=json.loads(record.read_bytes())
            new="Hand the sealed sample to the exhibit manager on Monday."
            changed["items"][0]["quote"]=new
            temp=record.with_suffix(".next")
            temp.write_text(json.dumps(changed,ensure_ascii=False)+"\n")
            temp.replace(record)
            opened,=calls.rows("--item=X")
            rechecked,=calls.rows(*query)
            assert opened["recorded_quote"]==new and new!=old and rechecked["action"]=="review"
            captures.append({"surface":surface,"original_record_sha256":info["record_sha256"],
                             "changed_record_sha256":digest(record.read_bytes()),"pointer_before_change":original,
                             "exact_after_change":opened,"focused_recheck_after_change":rechecked})
    write(a.out,{"pin":PIN,"scope":"deliberate record replacement between two successful read-only commands",
                 "captures":captures})
    print("Both surfaces opened the new quote by stable item ID. A fresh focused lookup marked it unverified.")
