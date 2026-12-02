#!/usr/bin/env python3
"""Rebuild all three helpers and compare every deterministic recorded return and grade."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import replay


def public_outputs(path):
    rows = replay.load_lines(path / "returns.jsonl")
    for row in rows:
        for surfaces in row["arms"].values():
            for run in surfaces.values():
                for event in run["events"]:
                    del event["elapsed_ns"]
    return rows


def verify(captured, regenerated):
    replay.require(public_outputs(captured) == public_outputs(regenerated),
                   "A case ID, staged input, command, raw output or parsed return differs")
    for name in ("graded.jsonl", "summary.json"):
        replay.require((captured / name).read_bytes() == (regenerated / name).read_bytes(),
                       name + " differs")
    packages = [json.loads((path / "prediction-receipt.json").read_bytes())["packages"]
                for path in (captured, regenerated)]
    replay.require(packages[0] == packages[1], "A product helper or release ZIP differs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", type=Path, default=replay.HERE.parent / "product/candidate.patch")
    parser.add_argument("--workers", type=int, default=3)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="rumbo-verify-") as temp:
        fresh = Path(temp)
        subprocess.run([sys.executable, "-B", replay.HERE / "replay.py", "--out", fresh,
                        "--patch", options.patch, "--workers", str(options.workers)], check=True)
        verify(replay.HERE / "evidence", fresh)
        print("Rebuilt 3 matching packages. Reproduced all raw CLI returns, 48 judgments per arm and the aggregate.")


if __name__ == "__main__":
    main()
