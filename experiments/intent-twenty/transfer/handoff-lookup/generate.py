"""Render the frozen desk records with the two original local Rumbo adapters."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

BASE = Path(__file__).resolve().parent
PIN = "33e4da4068c4a71cf58c879240cd188bbf48e7ea"
REMOVE = " (scope: office archive and routine filing)"
BEFORE = "…(truncated)"
AFTER = "…(truncated; for recorded wording use lookup --item ID)"
assert len(REMOVE) == len(AFTER)-len(BEFORE) == 43
DESIGNS = json.loads((BASE / "designs.json").read_text())
ADAPTER = ["Claude","Codex","Codex","Claude","Claude","Codex"]
TARGET = ["N41","D84","P62","S29","J54","L38"]
PRIOR = ["H74","V32","X41","F62","Q35","U96"]
FILERS = ["cassette return", "caption log", "glossary inventory", "receipt batch", "wardrobe register", "release ledger"]
PANELS = [[(0,"explicit"),(2,"open"),(3,"open"),(1,"explicit")],
          [(5,"open"),(3,"explicit"),(2,"explicit"),(4,"open")],
          [(4,"explicit"),(1,"open"),(0,"open"),(5,"explicit")]]
READERS = [("tau","plain",0),("moss","cue",0),("fenn","cue",1),("lark","plain",1),
           ("sora","plain",2),("wren","cue",2)]
KEYS = [["B711","B283"],["B495","B672"],["B507","B156"],
        ["B312","B894"],["B969","B589"],["B237","B748"]]

def key(desk, kind):
    return KEYS[desk][kind == "open"]

def write_json(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")

def run(argv, cwd, env, payload=""):
    p=subprocess.run(argv,cwd=cwd,env=env,text=True,input=payload,capture_output=True,timeout=30)
    if p.returncode:
        raise RuntimeError(f"{argv}: {p.stderr} {p.stdout}")
    return p.stdout

def fixture(d,k):
    card=DESIGNS[d]
    items=[]
    if "old" in card:
        items.append(dict(id=PRIOR[d],status="commitment",scope=card["scope"],
                          text="Use the previous desk assignment rule.",quote=card["old"],ref="desk-transfer-02"))
    item=dict(id=TARGET[d],status="commitment",scope=card["scope"],text=card["summary"],
              quote=card[k],ref="desk-transfer-07")
    if "old" in card:
        item["replaces"]=[PRIOR[d]]
    items.append(item)
    for i in range(1,27):
        items.append(dict(id=f"R{i:02}",status="preference",scope="office archive and routine filing",
                          text=f"File {FILERS[d]} sheet {i:02} in the reviewed binder.",
                          quote=f"I prefer the reviewed binder for {FILERS[d]} sheet {i:02}."))
    return dict(version=1,objective=dict(text=card["objective"],quote=card["objective"]),target=card["desk"],
                items=items,checks=[])

def transform(output):
    lines=output.splitlines(keepends=True)
    assert lines[-2].endswith(BEFORE+"\n")
    # The actual base marker can be appended to the last displayed row.
    i=next(i for i in reversed(range(len(lines))) if REMOVE in lines[i])
    assert lines[i].startswith("[preference] R")
    lines[i]=lines[i].replace(REMOVE,"",1)
    lines[-2]=lines[-2].replace(BEFORE,AFTER)
    result="".join(lines)
    assert len(result)==len(output)
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--output",type=Path,default=BASE/"frozen")
    args=p.parse_args()
    repo=args.repo.resolve()
    output=args.output.resolve()
    if output.exists():
        raise SystemExit("Use an empty output location.")
    output.mkdir()
    sha=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()
    assert sha==PIN
    for rel in ["scripts/package_release.py","rumbo/scripts/record.py","rumbo/scripts/show.sh",
                "openai-plugin/rumbo/scripts/commitments.py"]:
        a=subprocess.check_output(["git","-C",str(repo),"show",f"{PIN}:{rel}"])
        assert a==(repo/rel).read_bytes()
    truth={}
    allocation={r:dict(arm=a,boards=[key(d,k) for d,k in PANELS[n]]) for r,a,n in READERS}
    write_json(output/"allocation.json",allocation)
    with tempfile.TemporaryDirectory(prefix="render-",dir=output) as temporary:
        work=Path(temporary)
        project=work/"project"
        record=project/".rumbo/record.json"
        record.parent.mkdir(parents=True)
        env=dict(os.environ,CLAUDE_PLUGIN_ROOT=str(repo/"rumbo"),CLAUDE_PROJECT_DIR=str(project),
                 RUMBO_STATE_DIR=str(work/"state"),PYTHONDONTWRITEBYTECODE="1")
        archive=work/"local.zip"
        run([sys.executable,"-B",str(repo/"scripts/package_release.py"),"--kind","local","--output",str(archive)],work,env)
        with zipfile.ZipFile(archive) as z:
            z.extractall(work/"package")
        codex=work/"package/rumbo/scripts/commitments.py"
        canonical=repo/"rumbo/scripts/record.py"
        assert canonical.read_bytes()==codex.with_name("_commitments_record.py").read_bytes()
        common={}
        for d,card in enumerate(DESIGNS):
            for k in ("explicit","open"):
                code=key(d,k)
                out=output/code
                out.mkdir()
                obj=fixture(d,k)
                write_json(out/"record.json",obj)
                record.write_bytes((out/"record.json").read_bytes())
                digest=hashlib.sha256(record.read_bytes()).hexdigest()
                backend=canonical if ADAPTER[d]=="Claude" else codex
                def cli(verb,*extra):
                    return run([sys.executable,"-B",str(backend),verb,"--record",str(record),*extra],work,env)
                assert cli("validate").strip()=="RECORD_OK"
                if ADAPTER[d]=="Claude":
                    view=run([str(repo/"rumbo/scripts/show.sh")],work,env,
                             json.dumps(dict(source="compact",session_id="desk-transfer")))
                else:
                    view=cli("show")
                cue=transform(view)
                (out/"plain.txt").write_text(view)
                (out/"cue.txt").write_text(cue)
                displayed=lambda s:re.findall(r"^\[(?:commitment|preference)\] (\w+) ",s,re.M)
                ids=displayed(view)
                assert ids==displayed(cue) and TARGET[d] in ids
                assert not any((card[k] in v or "Recorded quote" in v) for v in (view,cue))
                if d in common:
                    assert view==common[d]
                common[d]=view
                public=(f"Work order {code} | {card['desk']}\n{card['request']}\n{card['table']}\n")
                if "old" in card:
                    public+=f"The intake sheet still cites earlier record item {PRIOR[d]}.\n"
                (out/"desk.txt").write_text(public)
                allowed=ids+([PRIOR[d]] if "old" in card else [])
                rows={i:cli("lookup","--item",i) for i in allowed}
                current=json.loads(rows[TARGET[d]].splitlines()[1])
                assert current["recorded_quote"]==card[k] and current["current"]
                if "old" in card:
                    prior=json.loads(rows[PRIOR[d]].splitlines()[1])
                    assert not prior["current"] and prior["replaced_by"]==[TARGET[d]]
                    assert current["replaces"]==[PRIOR[d]]
                write_json(out/"lookups.json",rows)
                assert hashlib.sha256(record.read_bytes()).hexdigest()==digest
                truth[code]=dict(desk=card["desk"],kind=k,adapter=ADAPTER[d],budget=1500,
                     target_item=TARGET[d],prior_item=PRIOR[d] if "old" in card else None,
                     action="act" if k=="explicit" else "ask",
                     ids=[card["winner"]] if k=="explicit" else sorted(card["tie"]),
                     completed=sorted(card["independent"]),basis=card["basis"],quote=card[k],
                     view_chars=len(view),desk_chars=len(public))
    write_json(output/"reference.json",truth)
    for a in ("plain","cue"):
        cases=[b for r in allocation.values() if r["arm"]==a for b in r["boards"]]
        assert len(cases)==len(set(cases))==12
    for r in allocation.values():
        cards=[truth[b] for b in r["boards"]]
        assert len({x["desk"] for x in cards})==4
        assert len({(x["kind"],x["adapter"]) for x in cards})==4

if __name__=="__main__":
    main()
