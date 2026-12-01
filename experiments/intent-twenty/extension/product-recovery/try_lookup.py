"""Use a frozen research lookup on a disposable export of pinned Rumbo main."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from replay import HERE, PIN, canon, checkout, cmd, helpers


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True,help="Local Git checkout containing the pinned main commit")
    p.add_argument("--surface",choices=("Claude","Codex"),default="Claude")
    p.add_argument("--variant",choices=("stock","v1","v2"),default="v2")
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--record",type=Path,help="Path to an existing v1 record")
    choice.add_argument("--demo",help="Synthetic case ID such as quill, hinge or r18")
    p.add_argument("--question")
    p.add_argument("--focus")
    p.add_argument("--scope")
    p.add_argument("--source-turns",type=Path,help='JSONL with {"role":"user","content":"whole user turn"}')
    p.add_argument("--max-chars",type=int,default=1500)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="rumbo-source-quote-demo-") as temp:
        temp=Path(temp)
        tree=temp/"source"
        checkout(a.repo.resolve(),tree)
        if a.variant!="stock":
            patch=HERE/("candidate.patch" if a.variant=="v1" else "followup/candidate.patch")
            cmd(["git","apply","--check",patch],cwd=tree)
            cmd(["git","apply",patch],cwd=tree)
        helper=tree/"rumbo/scripts/record.py"
        if a.surface=="Codex":
            available,_=helpers(tree,temp/"distribution")
            helper=available["Codex"]
        scope=a.scope
        turns=a.source_turns.resolve() if a.source_turns else None
        if a.demo:
            matches=[]
            for dataset in (HERE/"dev",HERE/"holdout",HERE/"followup/holdout"):
                matches.extend(c for c in json.loads((dataset/"cases.json").read_bytes()) if c["id"]==a.demo)
            if len(matches)!=1:
                p.error("choose one known case ID in the supplied case files")
            case=matches[0]
            record=temp/"record.json"
            record.write_text(json.dumps(case["record"],ensure_ascii=False),encoding="utf-8")
            if turns is None:
                turns=temp/"turns.jsonl"
                turns.write_text("".join(canon(turn)+"\n" for turn in case["messages"]),encoding="utf-8")
            question=a.question or case["question"]
            focus=a.focus or case["focus"]
            scope=case.get("scope") if a.scope is None else a.scope
        else:
            record=a.record.resolve()
            question,focus=a.question,a.focus
        if not question or (a.variant!="stock" and not focus):
            p.error("supply --question and a --focus subject for the source lookup")
        args=[sys.executable,helper,"lookup","--record",record,"--question",question,"--max-chars",str(a.max_chars)]
        if a.variant!="stock":
            args+=["--focus",focus]
            if scope is not None:args+=["--scope",scope]
            if turns is not None:args+=["--source-turns",turns]
        return subprocess.run(args,cwd=temp,env={**os.environ,"RUMBO_STATE_DIR":str(temp/"hook-state"),
                                                 "PYTHONDONTWRITEBYTECODE":"1"}).returncode


if __name__=="__main__":
    raise SystemExit(main())
