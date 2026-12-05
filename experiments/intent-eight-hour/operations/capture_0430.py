"""Capture the 04:30 Central upstream evidence once. The reporting owner publishes it."""
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys
import time

from upstream import LAB, inspect

DUE = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc).timestamp()


def capture(scratch):
    target = LAB / "upstream/0430.json"
    with (scratch / "upstream-check.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        while time.time() < DUE:
            time.sleep(min(30, max(0.01, DUE - time.time())))
        if target.exists():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        while time.time() < DUE + 240:
            try:
                result = inspect(True)
            except Exception as error:
                print(datetime.now(timezone.utc).isoformat(), repr(error), flush=True)
                time.sleep(3)
                continue
            pending = target.with_suffix(".pending")
            pending.write_text(json.dumps(result, indent=2) + "\n")
            os.replace(pending, target)
            print(result["checked_utc"], result["current_main"], flush=True)
            return
        raise SystemExit("The observation could not be captured before 04:34 Central.")


if __name__ == "__main__":
    capture(Path(sys.argv[1]))
