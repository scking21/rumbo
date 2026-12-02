"""Verify every delivered file and independently score stored real-helper evidence offline."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_bytes())


def main():
    manifest=ROOT/"MANIFEST.sha256"
    listed=set()
    for line in manifest.read_text().splitlines():
        wanted,name=line.split("  ",1)
        file=ROOT/name
        assert file.is_file() and file.is_relative_to(ROOT) and name not in listed
        assert hashlib.sha256(file.read_bytes()).hexdigest()==wanted, name
        listed.add(name)
    files={p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
           if p.is_file() and p!=manifest and "__pycache__" not in p.parts}
    assert listed==files,(listed-files,files-listed)
    with tempfile.TemporaryDirectory(prefix="rumbo-offline-receipts-") as tmp:
        tmp=Path(tmp)
        subprocess.run([sys.executable,"-B",ROOT/"verify.py","--data",ROOT/"holdout",
                        "--evidence",ROOT/"evidence","--out",tmp/"first.json"],check=True)
        subprocess.run([sys.executable,"-B",ROOT/"followup/verify_followup.py",
                        "--out",tmp/"second.json"],check=True)
        assert load(tmp/"first.json")==load(ROOT/"evidence/independent-audit.json")
        assert load(tmp/"second.json")==load(ROOT/"followup/evidence/independent-audit.json")
    d=ROOT/"followup/sensitivity/evidence"
    obs=load(d/"observations.json")
    events={(e["case"],e["surface"],e["arm"]):e for e in
            (json.loads(line) for line in (d/"events.jsonl").read_text().splitlines())}
    assert len(events)==len(obs)==162
    pairs={}
    for o in obs:
        key=(o["case"],o["surface"],o["condition"])
        e=events[key]
        lines=e["stdout"].splitlines()
        assert json.loads(lines[1])==o["packet"] and len(lines)==3 and e["rc"]==0
        q=o["packet"]
        assert q["action"]==o["actual"]["action"]
        assert sorted(i["id"] for i in q["evidence"])==sorted(o["actual"]["evidence"])
        pairs[key]=q
    for c,s,condition in pairs:
        assert pairs[(c,"Claude",condition)]==pairs[(c,"Codex",condition)]
    changed=load(d/"pairs.json")
    for condition,total in (("shorten_focus",19),("omit_scope",17)):
        hit=[r for r in changed if r["surface"]=="Claude" and r["condition"]==condition]
        assert len(hit)==24 and sum(r["after"]["original_score"]["joint"] for r in hit)==total
    upstream=load(ROOT/"followup/upstream.json")["tests"]
    assert all(t["rc"]==0 for t in upstream) and len(upstream)==3
    st=load(ROOT/"tracked_handoff.json")["snapshots"]
    assert len(st)==4 and all(r["before_lookup"]["outcome"]["effective_status"]=="verified"
                             and r["after_artifact_change"]["outcome"]["effective_status"]=="runnable" for r in st)
    print(f"Verified {len(listed)} file digests, 162 sensitivity packets and the tracked handoff.")


if __name__=="__main__":
    main()
