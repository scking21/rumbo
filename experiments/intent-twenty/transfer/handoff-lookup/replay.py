"""Replay the frozen trial; --repo additionally regenerates all views and exact lookup responses."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from register import hashes

BASE=Path(__file__).resolve().parent

def filehashes(folder):
    return {str(x.relative_to(folder)):hashlib.sha256(x.read_bytes()).hexdigest()
            for x in sorted(folder.rglob("*")) if x.is_file()}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,help="Pinned clean Rumbo checkout for regenerating the renderer evidence.")
    args=p.parse_args()
    registration=json.loads((BASE/"registration.json").read_text())
    assert hashes()==registration["sha256"]
    ev=[json.loads(l) for l in (BASE/"evidence/events.jsonl").read_text().splitlines()]
    start=dt.datetime.fromisoformat(registration["registered_utc"])
    assert all(dt.datetime.fromisoformat(e["utc"])>start for e in ev)
    dispatch=[json.loads(l) for l in (BASE/"evidence/dispatch.jsonl").read_text().splitlines()]
    returned=[json.loads(l) for l in (BASE/"evidence/reader-returns.jsonl").read_text().splitlines()]
    assert len(dispatch)==len({x["reader"] for x in dispatch})==6
    assert len(returned)==len({x["reader"] for x in returned})==6
    for r in dispatch:
        launched=dt.datetime.fromisoformat(r["dispatch_window_start_utc"])
        assert start<=launched<=min(dt.datetime.fromisoformat(x["utc"]) for x in ev if x["reader"]==r["reader"])
        assert r["fork_turns"]=="none"
    for r in returned:
        assert r["confirmation"]=="Shift complete."
        delivered=dt.datetime.fromisoformat(r["coordinator_receipt_logged_utc"])
        assert delivered>=max(dt.datetime.fromisoformat(x["utc"]) for x in ev if x["reader"]==r["reader"])
        assert any(x["board"] is None and x["reader"]==r["reader"] for x in ev)
    subprocess.run([sys.executable,"-B",str(BASE/"score.py")],check=True)
    closure=json.loads((BASE/"evidence/closure.json").read_text())
    for name,h in closure["sha256"].items():
        assert hashlib.sha256((BASE/name).read_bytes()).hexdigest()==h,name
    records=json.loads((BASE/"frozen/reference.json").read_text())
    audit=json.loads((BASE/"audit/answers.json").read_text())
    assert len(audit)==len(records) and set(records)=={row["case"] for row in audit}
    for row in audit:
        ref=records[row["case"]]
        assert row["action"]==ref["action"]
        assert sorted(row["ids"])==ref["ids"]
        assert sorted(row["completed"])==ref["completed"]
    if args.repo:
        with tempfile.TemporaryDirectory() as t:
            output=Path(t)/"frozen"
            subprocess.run([sys.executable,"-B",str(BASE/"generate.py"),"--repo",str(args.repo),
                            "--output",str(output)],check=True)
            assert filehashes(output)==filehashes(BASE/"frozen")
        print("Rebuilt every baseline, candidate, public table, reference and adapter lookup byte for byte.")
    print("Verified registration, reader chronology, response ledger and closure.")

if __name__=="__main__":
    main()
