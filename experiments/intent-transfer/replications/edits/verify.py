"""Recompute the registered comparison and the exploratory editor composition offline."""
import filecmp
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
STUDY = HERE.parents[1]


def main():
    python = [sys.executable, "-B"]
    subprocess.run(python + [HERE.parent / "registered/edit-readers-1pm/verify_capture.py"], check=True)
    with tempfile.TemporaryDirectory() as work:
        for program, outputs in [
            ("evaluate.py", ("trials.jsonl", "results.json")),
            ("compose.py", ("composed-trials.jsonl", "composed-results.json")),
        ]:
            subprocess.run(python + [HERE / program, "--study-root", STUDY, "--out", work], check=True)
            for name in outputs:
                if not filecmp.cmp(HERE / name, Path(work) / name, shallow=False):
                    raise SystemExit(f"Recomputed output differs from {name}")
    subprocess.run(python + [HERE / "independent_check.py"], check=True)
    print("Verified all 90 direct trials and 108 exploratory editor compositions.")


if __name__ == "__main__":
    main()
