"""Regenerate native bounded views and each exact-item native lookup from pinned Git bytes."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from candidate import render

BASE=Path(__file__).resolve().parent
PIN="33e4da4068c4a71cf58c879240cd188bbf48e7ea"

def run(args,cwd,env,payload=""):
    proc=subprocess.run(args,cwd=cwd,env=env,input=payload,text=True,capture_output=True,timeout=90)
    if proc.returncode:
        raise RuntimeError(f"{args}: {proc.stderr} {proc.stdout}")
    return proc.stdout

def generate(repo,fixtures,out,scratch):
    if out.exists():
        raise SystemExit(f"Output exists: {out}")
    out.mkdir(parents=True)
    fixtures=fixtures.resolve()
    base_files=["record.json","desk.txt","key.json"]
    cases=sorted(p for p in fixtures.iterdir() if p.is_dir() and any((p/f).exists() for f in base_files))
    if not cases:
        raise ValueError("No case directories.")
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        work=Path(temp)
        pin=work/"repo"
        pin.mkdir()
        binary=subprocess.check_output(["git","-C",str(repo),"archive",PIN])
        with tarfile.open(fileobj=io.BytesIO(binary)) as t:
            t.extractall(path=pin,filter="data")
        project=work/"project"
        record=project/".rumbo/record.json"
        record.parent.mkdir(parents=True)
        pkg=work/"package";pkg.mkdir()
        env=dict(os.environ,CLAUDE_PLUGIN_ROOT=str(pin/"rumbo"),CLAUDE_PROJECT_DIR=str(project),
                 RUMBO_STATE_DIR=str(work/"state"),PYTHONDONTWRITEBYTECODE="1")
        archive=work/"local.zip"
        run([sys.executable,"-B",str(pin/"scripts/package_release.py"),"--kind","local","--output",str(archive)],work,env)
        with zipfile.ZipFile(archive) as z:
            z.extractall(pkg)
        claude=pin/"rumbo/scripts/record.py"
        codex=pkg/"rumbo/scripts/commitments.py"
        assert claude.read_bytes()==codex.with_name("_commitments_record.py").read_bytes()
        metadata=dict(pin=PIN,source_archive_sha256=hashlib.sha256(binary).hexdigest(),
                      canonical_sha256=hashlib.sha256(claude.read_bytes()).hexdigest(),
                      codex_entry_sha256=hashlib.sha256(codex.read_bytes()).hexdigest(),
                      claude_hook_sha256=hashlib.sha256((pin/"rumbo/scripts/show.sh").read_bytes()).hexdigest(),
                      case_count=len(cases))
        (out/"source.json").write_text(json.dumps(metadata,indent=2)+"\n")
        for case in cases:
            dest=out/case.name
            dest.mkdir()
            for filename in base_files:
                shutil.copyfile(case/filename,dest/filename)
            record.write_bytes((case/"record.json").read_bytes())
            obj=json.loads(record.read_text())
            digest=record.read_bytes()
            for adapter,backend in (("Claude",claude),("Codex",codex)):
                loc=dest/adapter;loc.mkdir()
                def native(verb,*extra):
                    return run([sys.executable,"-B",str(backend),verb,"--record",str(record),*extra],work,env)
                assert native("validate").strip()=="RECORD_OK",case
                if adapter=="Claude":
                    baseline=run([str(pin/"rumbo/scripts/show.sh")],work,env,
                         json.dumps(dict(source="compact",session_id="quote-placement-study")))
                else:
                    baseline=native("show")
                candidate=render(obj,baseline)
                assert len(candidate)<=len(baseline)
                (loc/"baseline.txt").write_text(baseline)
                (loc/"candidate.txt").write_text(candidate)
                lookups={}
                for item in obj["items"]:
                    ident=item["id"]
                    payload=native("lookup","--item",ident)
                    native_row=json.loads(payload.splitlines()[1])
                    assert native_row["id"]==ident and native_row["recorded_quote"]==item["quote"]
                    lookups[ident]=payload
                (loc/"lookups.json").write_text(json.dumps(lookups,ensure_ascii=False,indent=2)+"\n")
                assert record.read_bytes()==digest
            print(case.name,flush=True)
            
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--repo",required=True,type=Path)
    p.add_argument("--fixtures",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    generate(args.repo,args.fixtures,args.output,BASE)
