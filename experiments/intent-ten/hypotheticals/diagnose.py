"""Post-score checks for the capacity miss and a fixed production record."""
import argparse
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from predict import State, decode, predict

ROOT = Path(__file__).resolve().parent


def transcript_cli(scratch):
    cli = ROOT.parents[2] / "rumbo/scripts/record.py"
    objective = "Choose a spool for the order."
    quote = "Use Teal for the order."
    frame = {
        "imagined": "Suppose we tried a different spool, just to get a price.",
        "real": "Back to the real order. I have chosen a different spool.",
        "absent_quote_control": "Suppose we tried a different spool, just to get a price.",
    }
    fixed = {"version": 1, "objective": {"text": objective, "quote": objective}, "checks": [],
             "items": [{"id": "I1", "status": "commitment", "text": quote, "quote": quote, "ref": "user-4"}]}
    results = {}
    for name, switch in frame.items():
        user_turns = [objective, "Use Ochre for the order.", switch,
                      "I will sleep on it." if name == "absent_quote_control" else quote]
        turns = [{"type": "user", "uuid": f"user-{i}", "message": {"role": "user", "content": text}}
                 for i, text in enumerate(user_turns, 1)]
        with TemporaryDirectory(dir=scratch) as tmp:
            project = Path(tmp)
            (project / "record.json").write_text(json.dumps(fixed))
            (project / "history.jsonl").write_text("".join(json.dumps(turn) + "\n" for turn in turns))
            run = subprocess.run([sys.executable, str(cli), "check", "--record", "record.json", "--transcript", "history.jsonl"],
                                 cwd=project, text=True, capture_output=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        observation = {"catalog": ["Ochre", "Teal"], "user_turns": user_turns, "record": fixed}
        results[name] = {"input": observation, "real_choice": "Teal" if name == "real" else "Ochre",
                         "predictions": predict(observation), "cli_exit": run.returncode,
                         "cli_stdout": run.stdout, "cli_stderr": run.stderr}
    assert [case["cli_exit"] for case in results.values()] == [0, 0, 1]
    return {"cli_sha256": hashlib.sha256(cli.read_bytes()).hexdigest(), "observations": results}


def capacity():
    keys = {r["id"]: r for line in (ROOT / "key.jsonl").read_text().splitlines() if (r := json.loads(line))}
    counts = {split: {size: 0 for size in (1, 2, 3)} for split in ("controlled", "transfer")}
    changes = []
    for line in (ROOT / "cases.jsonl").read_text().splitlines():
        row = json.loads(line)
        obs, key = row["input"], keys[row["id"]]
        results = {}
        for size in (1, 2, 3):
            state = State("frames")
            state.closed = deque(maxlen=size)
            for turn in obs["user_turns"]:
                state.consume(decode(turn, obs["catalog"]))
            results[size] = state.actual
            counts[key["split"]][size] += int(state.actual == key["gold"])
        if len(set(results.values())) > 1:
            changes.append({"id": row["id"], "family": key["family"], "gold": key["gold"], "by_capacity": results})
    return {"exact_by_closed_capacity": counts, "changed_cases": changes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = {"capacity": capacity(), "record_check": transcript_cli(args.scratch)}
    args.out.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
