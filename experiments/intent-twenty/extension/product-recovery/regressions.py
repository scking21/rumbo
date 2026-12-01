"""Run existing upstream and additional opt-in compatibility checks in clean exports."""
import argparse
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from replay import Calls, HERE, PIN, checkout, cmd, digest, focused, helpers, keyview, score_result, stage, write


def main(repo, output):
    cases = json.loads((HERE/"dev/cases.json").read_bytes())
    expected = {row["id"]:row for row in json.loads((HERE/"dev/gold.json").read_bytes())}
    rows, compatibility = [], []
    with tempfile.TemporaryDirectory(prefix="rumbo-lookup-regressions-") as tmp:
        root=Path(tmp)
        stock=root/"stock"
        proposed=root/"candidate"
        checkout(repo,stock)
        checkout(repo,proposed)
        cmd(["git","apply","--check",HERE/"candidate.patch"],cwd=proposed)
        cmd(["git","apply",HERE/"candidate.patch"],cwd=proposed)
        variants={v:helpers(d,root/(v+"-pack"))[0] for v,d in (("stock",stock),("candidate",proposed))}
        upstream=[]
        for test in ("rumbo/tests/test_intent_lookup.py", "tests/test_codex_commitments.py", "tests/test_handoff_receipt.py"):
            start=time.perf_counter_ns()
            proc=subprocess.run([sys.executable,"-m","unittest","discover","-s",str(Path(test).parent),"-p",Path(test).name],
                                cwd=proposed,text=True,capture_output=True)
            upstream.append({"test_file":test,"rc":proc.returncode,"log":proc.stdout+proc.stderr,
                             "wall_ns":time.perf_counter_ns()-start})
        for surface in ("Claude","Codex"):
            for i,case in enumerate(cases):
                rootcase=root/f"project-{surface}-{i}"
                logs=io.StringIO()
                helper=variants["candidate"][surface]
                calls=Calls(rootcase,helper,logs,case["id"],surface,"candidate")
                info=stage(case,calls,True)
                raw=(rootcase/".rumbo/record.json").read_bytes()
                packet=focused(case,calls)
                grade=score_result("focused",packet,expected[case["id"]],case["record"])
                rows.append({"case":case["id"],"surface":surface,"packet":packet,"score":grade,"handoff":info["handoff"]})
                original=Calls(rootcase,variants["stock"][surface],logs,case["id"],surface,"stock")
                commands=[("show",),("lookup","--question",case["question"]),
                          ("lookup","--item="+case["record"]["items"][0]["id"])]
                same=all(original.run(*a).stdout==calls.run(*a).stdout for a in commands)
                assert same and raw==(rootcase/".rumbo/record.json").read_bytes()
                compatibility.append({"case":case["id"],"surface":surface,"ordinary_show_question_exact":same})
            # Boundary probes with one disposable ordinary record.
            checks = []
            args=("lookup","--question","What quantity?", "--focus","prop table")
            def probe(name, argv, expect, why=None):
                proc=calls.run(*argv,allowed=(0,1,2))
                assert proc.returncode==expect and (why is None or why in proc.stdout+proc.stderr), name
                checks.append({"name":name,"rc":proc.returncode,"has_expected_diagnostic":why is None or why in proc.stdout+proc.stderr})
            probe("missing-source-file",[*args,"--source-turns","absent.jsonl"],2,"SOURCE_TURNS_UNREADABLE")
            probe("no-source-supplied",args,0,"whole_user_turn_unverified")
            probe("blank-scope",[*args,"--scope","  "],2,"SCOPE_MUST_BE_NONEMPTY")
            probe("zero-budget",[*args,"--max-chars","0"],2,"LOOKUP_LIMIT_TOO_SMALL")
            probe("unmodified-exact-requires-no-focus",["lookup","--item=J","--focus","prop table"],2,"FOCUS_REQUIRES_QUESTION")
            probe("missing-focus",["lookup","--question","prop table","--scope","South"],2,"REQUIRE_FOCUS")
            (rootcase/"invalid.jsonl").write_text('{"role":[],"content":"test"}\n')
            probe("bad-role",[*args,"--source-turns","invalid.jsonl"],2,"SOURCE_TURNS_UNREADABLE")
            (rootcase/"invalid.jsonl").write_bytes(b'{"role":"user","content":"'+b'q'*(8*1024*1024)+b'"}\n')
            probe("size-bound",[*args,"--source-turns","invalid.jsonl"],2,"source export exceeds")
            compatibility.append({"surface":surface,"diagnostics":checks})
    write(output,{"pin":PIN,"patch_sha256":digest((HERE/"candidate.patch").read_bytes()),"upstream":upstream,
              "cases":rows,"compatibility":compatibility})
    failures=[(r["case"],r["surface"],r["score"]) for r in rows if not r["score"]["joint"]]
    print("development failures",failures)
    print("upstream results",[(r["test_file"],r["rc"],r["log"][-150:]) for r in upstream])
    if any(r["rc"] for r in upstream) or failures:
        raise SystemExit(1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    main(a.repo.resolve(),a.out.resolve())
