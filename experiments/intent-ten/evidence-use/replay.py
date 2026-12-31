"""Verify the enrollment freeze, reconstruct assignments, and replay logged native commands."""
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CLI = REPO / "rumbo/scripts/record.py"
FREEZE_SHA256 = "15fecd74afe5fbc38520ad6e25f1b0266d7216a6c85dcae9126ba62c5d164b67"
# Printed command paths contribute to the original display digests.
LIVE_PATH = "/workspace/scratch/rumbo-ten/evidence-use/card.py"
# Run the exact frozen source with its original logical filename, even from another checkout.
LAUNCH = """
import sys
from pathlib import Path
source, displayed = sys.argv[1:3]
sys.argv = [displayed, *sys.argv[3:]]
exec(compile(Path(source).read_bytes(), displayed, "exec"), {"__name__": "__main__", "__file__": displayed})
"""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_freeze(temporary):
    manifest = HERE / "freeze.json"
    if digest(manifest) != FREEZE_SHA256:
        raise ValueError("Enrollment manifest has changed")
    for name, expected in json.loads(manifest.read_text()).items():
        path = CLI if name == "rumbo/scripts/record.py" else HERE / name
        if digest(path) != expected:
            raise ValueError(f"Frozen file differs: {name}")
    regenerated = temporary / "regenerated"
    subprocess.run([sys.executable, str(HERE / "design.py"), str(regenerated)], check=True)
    expected = HERE / "generated"
    before = {p.relative_to(expected): p.read_bytes() for p in expected.rglob("*.json")}
    after = {p.relative_to(regenerated): p.read_bytes() for p in regenerated.rglob("*.json")}
    if after != before:
        raise ValueError("Seeded assignment or record bytes changed")


def replay_reader(sid, events, logs):
    env = dict(os.environ, RUMBO_PACKET_ROOT=str(HERE), RUMBO_SESSION_LOGS=str(logs),
               RUMBO_RECORD_CLI=str(CLI), PYTHONDONTWRITEBYTECODE="1")
    previous = None
    for event in events:
        kind = event["event"]
        if kind == "show":
            # Submitting an answer also prints and journals the next assigned card.
            if previous == "answer":
                previous = kind
                continue
            args = ["next"]
        elif kind == "lookup":
            args = ["read", event["token"]]
        elif kind == "answer":
            args = ["answer", event["token"], event["choice"]]
        else:
            raise ValueError(f"Unrecognized event: {kind}")
        cmd = [sys.executable, "-c", LAUNCH, str(HERE / "runner-frozen.py"), LIVE_PATH, sid, *args]
        proc = subprocess.run(cmd, capture_output=True, env=env, timeout=30)
        if proc.returncode != event.get("exit_code", 0):
            raise ValueError(f"Runner returned {proc.returncode}: {proc.stderr!r}")
        if kind == "lookup" and (len(proc.stdout) != event["bytes"] or
                                 hashlib.sha256(proc.stdout).hexdigest() != event["stdout_sha256"]):
            raise ValueError(f"Actual lookup output differs for {event['item']}")
        previous = kind

    def payload(event):
        return {k: v for k, v in event.items() if k not in ("reader", "seq", "elapsed_us", "time")}

    actual_path = logs / (sid + ".jsonl")
    actual = [json.loads(line) for line in actual_path.read_text().splitlines()] if events else []
    if [payload(e) for e in actual] != [payload(e) for e in events]:
        raise ValueError("Replayed event payloads differ from the native journal")


def main():
    sessions = json.loads((HERE / "generated/sessions.json").read_text())
    grouped = defaultdict(list)
    for line in (HERE / "observed/events.jsonl").read_text().splitlines():
        event = json.loads(line)
        grouped[event["reader"]].append(event)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        verify_freeze(tmp)
        for index, sid in enumerate(sessions, start=1):
            replay_reader(sid, grouped[f"R{index:02d}"], tmp / "logs")
    subprocess.run([sys.executable, str(HERE / "score.py")], check=True)
    print("Freeze, seeded inputs, displayed-card hashes, actual lookup bytes and answer journals verified.")


if __name__ == "__main__":
    main()
