"""Smoke-test a tracked project through both outcome and quote lookup surfaces."""
import argparse
import io
import json
from pathlib import Path
import tempfile
from replay import Calls, HERE, PIN, canon, checkout, cmd, digest, focused, helpers, stage, write


def run(repo, output):
    case=next(c for c in json.loads((HERE/"holdout/cases.json").read_bytes()) if c["id"]=="quill")
    plan=b"Print the packing sheet.\n"
    record=case["record"]
    record["target"]="Prepare the poetry box packing sheet"
    record["outcomes"]=[
        {"id":"sheet","text":"Write the packing sheet","owner":"assistant","acceptance":"Read it back",
         "status":"verified","evidence":"Read back the saved sheet",
         "artifacts":[{"path":"packing-sheet.txt","sha256":digest(plan)}]},
        {"id":"card","text":"Decide the contents card","owner":"user","acceptance":"One current instruction",
         "status":"blocked","blocker":"Two current instructions disagree",
         "restart_trigger":"The owner chooses one instruction"},
        {"id":"envelopes","text":"Count envelopes","owner":"assistant","acceptance":"Record the count",
         "status":"runnable","next_action":"Count the box of envelopes"}]
    snapshots=[]
    with tempfile.TemporaryDirectory(prefix="rumbo-tracked-lookup-") as tmp:
        base=Path(tmp)
        for variant,patch in (("stock",None),("v2",HERE/"followup/candidate.patch")):
            tree=base/variant
            checkout(repo,tree)
            if patch:cmd(["git","apply",patch],cwd=tree)
            programs,_=helpers(tree,base/("dist-"+variant))
            for surface,helper in programs.items():
                project=base/(variant+"-"+surface)
                calls=Calls(project,helper,io.StringIO(),case["id"],surface,variant)
                project.mkdir()
                artifact=project/"packing-sheet.txt"
                artifact.write_bytes(plan)
                info=stage(case,calls,True)
                record_sha=info["record_sha256"]
                def receipt():
                    result=calls.run("handoff","--root",".","--receipt-for","sheet",
                                     "--reviewed-record-sha256",record_sha,allowed=(0,1))
                    value=json.loads(result.stdout)
                    value["project_root"]="<PROJECT>"
                    return value
                before=receipt()
                if variant=="v2":
                    quotes=focused(case,calls)
                    assert quotes["action"]=="review" and {r["id"] for r in quotes["evidence"]}=={"q2","q3"}
                else:
                    quotes=calls.rows("--question",case["question"])
                unchanged=receipt()
                assert unchanged==before
                artifact.write_bytes(b"Print the revised packing sheet.\n")
                stale=receipt()
                assert before["outcome"]["effective_status"]=="verified"
                assert stale["outcome"]["effective_status"]=="runnable"
                assert before["record_sha256"]==stale["record_sha256"]==record_sha
                snapshots.append({"variant":variant,"surface":surface,"record_sha256":record_sha,
                                  "normal_handoff":info["handoff"],"before_lookup":before,"lookup":quotes,
                                  "receipt_unchanged_after_lookup":True,"after_artifact_change":stale})
        for name in ("before_lookup","after_artifact_change"):
            assert len({canon(s[name]) for s in snapshots})==1
    write(output,{"pin":PIN,"patch_sha256":digest((HERE/"followup/candidate.patch").read_bytes()),"snapshots":snapshots})
    print("Tracked handoff and stale artifact detected on both variants and both surfaces.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.repo.resolve(),a.out.resolve())
