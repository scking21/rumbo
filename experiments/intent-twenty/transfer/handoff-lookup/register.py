"""Freeze or verify every input, assignment, view, lookup and scoring rule."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import sys

BASE=Path(__file__).resolve().parent
NAMES=["PROTOCOL.md","instructions.txt","generate.py","designs.json","client.py","service.py","score.py","register.py"]
def hashes():
    files=[BASE/f for f in NAMES]+sorted(x for x in (BASE/"frozen").rglob("*") if x.is_file())
    return {str(f.relative_to(BASE)):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}

def main():
    name=BASE/"registration.json"
    if sys.argv[1:]==["freeze"]:
        if name.exists():
            raise SystemExit("Registration already exists.")
        name.write_text(json.dumps({"registered_utc":dt.datetime.now(dt.UTC).isoformat(timespec="microseconds"),
            "coordinator_first_seen_utc":"2026-12-01T20:03:23Z","reader_session_model":"Fresh native Codex contexts, platform default inherited; exact backend identifier and sampling settings unexposed.",
            "hard_stop_utc":"2026-12-01T22:00:00Z","sha256":hashes()},indent=2)+"\n")
    saved=json.loads(name.read_text())
    assert hashes()==saved["sha256"]
    print(len(saved["sha256"]),"frozen artifacts",hashlib.sha256(name.read_bytes()).hexdigest())
if __name__=="__main__":
    main()
