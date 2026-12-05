"""Compare advertised branch heads around the user-requested upstream observation."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

REPO = Path(__file__).resolve().parents[3]
OWN = "codex/intent-eight-hour-dec02"


def snapshot():
    observed = datetime.now(timezone.utc).isoformat()
    raw = subprocess.check_output(["git", "ls-remote", "--heads", "origin"], cwd=REPO, text=True, timeout=15)
    heads = {}
    for line in raw.splitlines():
        sha, ref = line.split()
        heads[ref.removeprefix("refs/heads/")] = sha
    return {"observed_utc": observed, "heads": heads}


def changes(before, after):
    old = before["heads"]
    new = after["heads"]
    rows = []
    for branch in sorted((old.keys() | new.keys()) - {OWN}):
        if old.get(branch) != new.get(branch):
            rows.append({"branch": branch, "before": old.get(branch), "after": new.get(branch)})
    return {
        "before_utc": before["observed_utc"],
        "after_utc": after["observed_utc"],
        "other_changed_heads": rows,
        "heads_observed": len(new),
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2, sort_keys=True))
