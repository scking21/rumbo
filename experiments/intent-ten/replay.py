"""Replay the saved comparisons from any directory with Python 3.10 or later."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent


def run(study, program, *args):
    result = subprocess.run(
        [sys.executable, program, *map(str, args)], cwd=ROOT / study,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    if result.returncode:
        raise SystemExit(f"{study}/{program} failed\n{result.stdout}")
    return result.stdout.encode("utf-8")


def compare(actual, expected):
    if actual != expected.read_bytes():
        raise SystemExit(f"Replay differs from {expected.relative_to(ROOT)}")


def replay(out, archive):
    menu = out / "menu.json"
    run("menu-reference", "evaluate.py", "--out", menu)
    compare(menu.read_bytes(), ROOT / "menu-reference/results.json")
    print("PASS  menu reference")
    run("delegation", "evaluate.py")
    compare(run("delegation", "independent_probe.py"), ROOT / "delegation/probe-results.json")
    print("PASS  delegation and independent probes")
    conditional = out / "conditional.json"
    run("conditional-actions", "evaluate.py", "--out", conditional)
    compare(conditional.read_bytes(), ROOT / "conditional-actions/results.json")
    print("PASS  conditional actions")
    clarification = out / "clarification"
    run("clarifying-question", "run.py", "--out", clarification)
    for filename in ("cells.csv", "summary.json"):
        compare((clarification / filename).read_bytes(), ROOT / "clarifying-question/results" / filename)
    print("PASS  clarifying questions")
    for program in ("make_packets.py", "run.py", "audio.py"):
        run("dictation", program, "--verify")
    print("PASS  dictation policies and archived speech decodes")
    compare(run("cross-language", "score.py"), ROOT / "cross-language/scores.txt")
    if archive:
        run("cross-language", "run.py", archive.resolve())
        print("PASS  cross-language scoring and upstream prediction rebuild")
    else:
        print("PASS  cross-language scoring from archived predictions")

    for study in ("preferences", "hypotheticals", "membership"):
        result = out / f"{study}.json"
        run(study, "evaluate.py", "--out", result)
        compare(result.read_bytes(), ROOT / study / "results.json")
        print(f"PASS  {study}")
    diagnostics = out / "hypothetical-diagnostics.json"
    run("hypotheticals", "diagnose.py", "--scratch", out, "--out", diagnostics)
    compare(diagnostics.read_bytes(), ROOT / "hypotheticals/diagnostics.json")
    run("evidence-use", "replay.py")
    print("PASS  observed agent tool use and independent scoring")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--massive-archive", type=Path,
                        help="also rebuild predictions from the official MASSIVE 1.0 tar.gz")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        replay(Path(temporary), options.massive_archive)
