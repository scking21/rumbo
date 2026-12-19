"""Run the ten frozen studies offline and check the published measurements."""

import filecmp
import gzip
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(directory, *arguments):
    print(f"  {directory.name}/{arguments[0]}", flush=True)
    subprocess.run([sys.executable, "-B", *arguments], cwd=directory, check=True)


def compare(expected, actual):
    if expected.suffix == ".gz":
        with gzip.open(expected, "rb") as left, gzip.open(actual, "rb") as right:
            equal = left.read() == right.read()
    else:
        equal = filecmp.cmp(expected, actual, shallow=False)
    if not equal:
        raise ValueError(f"Replay differs from {expected.relative_to(ROOT)}")


def verify_manifest(manifest):
    for line in manifest.read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        if hashlib.sha256((manifest.parent / filename).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {filename}")


def main():
    with tempfile.TemporaryDirectory(prefix="rumbo-intent-transfer-") as directory:
        work = Path(directory)
        run(ROOT / "civil-time", "replay.py")
        run(ROOT / "edits", "replay.py")

        run(ROOT / "examples", "run.py", "--summary", work / "examples.csv",
            "--items", work / "items.csv")
        compare(ROOT / "examples/results.csv", work / "examples.csv")

        run(ROOT / "metric-intent", "study.py", "--out", work / "metric")
        for name in ("predictions.tsv", "scores.json"):
            compare(ROOT / "metric-intent/results" / name, work / "metric" / name)

        verify_manifest(ROOT / "multiple-requests/SHA256SUMS")
        run(ROOT / "multiple-requests", "run.py", "--out", work / "multiple")
        for name in ("predictions.json.gz", "selection.json", "results.json"):
            compare(ROOT / "multiple-requests" / name, work / "multiple" / name)
        run(ROOT / "multiple-requests", "score.py", "--out", work / "rescored.json")
        compare(ROOT / "multiple-requests/results.json", work / "rescored.json")

        verify_manifest(ROOT / "out-of-scope/SHA256SUMS")
        run(ROOT / "out-of-scope", "score.py", "--check")
        run(ROOT / "paraphrase", "score.py", "--verify", "results.json")
        run(ROOT / "preference-memory", "run.py")
        run(ROOT / "preference-memory", "wording/run.py")

        retry = shutil.copytree(ROOT / "retry", work / "retry")
        for name in ("results.json", "examples.json"):
            (retry / name).unlink()
        run(retry, "evaluate.py")
        run(retry, "verify.py")
        for name in ("results.json", "examples.json"):
            compare(ROOT / "retry" / name, retry / name)

        run(ROOT / "visual", "verify_capture.py")
        run(ROOT / "visual", "score.py", "--check")
    print("Verified all ten primary studies.")


if __name__ == "__main__":
    main()
