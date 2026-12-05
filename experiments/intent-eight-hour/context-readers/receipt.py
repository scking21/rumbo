"""Log first dispatches and captures; verification requires exactly one of each."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
LEDGER=BASE/"evidence"/"transport.jsonl"


def verify():
    entries=[json.loads(s) for s in LEDGER.read_text().splitlines()]
    order={}
    for row in entries:
        key=(row["worker"],row["event"])
        assert key not in order
        if row["event"]=="received":
            assert (row["worker"],"sent") in order
        path=BASE/row["path"]
        assert sha256(path.read_bytes()).hexdigest()==row["sha256"]
        order[key]=row["observed_at_utc"]
    names={f"R{i:02d}" for i in range(1,17)} | {f"G{p}{s}" for p in (1,2) for s in range(1,5)}
    assert set(order)=={(n,e) for n in names for e in ("sent","received")}
    print("Verified all 48 dispatch/capture hashes.")


if __name__=="__main__":
    if sys.argv[1]=="verify":
        verify()
    else:
        event=sys.argv[1]
        assert event in ("sent","received")
        for worker in sys.argv[2:]:
            path=Path("packets" if event=="sent" else "returns")/f"{worker}.json"
            raw=(BASE/path).read_bytes()
            json.loads(raw)
            row=dict(observed_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     event=event,worker=worker,session=f"/root/outcome_handoff_8h/cr_{worker.lower()}",
                     path=path.as_posix(),sha256=sha256(raw).hexdigest())
            with LEDGER.open("a") as f:
                f.write(json.dumps(row)+"\n")
