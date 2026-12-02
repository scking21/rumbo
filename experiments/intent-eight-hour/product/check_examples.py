"""Replay the five developer-authored counterexamples against the frozen normal CLI."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    args = parser.parse_args()
    source = Path(__file__).resolve().with_name("limitations.json")
    observations = json.loads(source.read_bytes())
    if hashlib.sha256(args.runtime.read_bytes()).hexdigest() != observations["runtime_sha256"]:
        parser.error("Runtime differs from the frozen examples")
    with tempfile.TemporaryDirectory() as folder:
        record = Path(folder) / "record.json"
        for case in observations["cases"]:
            record.write_text(json.dumps({
                "version": 1, "objective": {"text": "Plan work", "quote": "Plan work."},
                "items": [{"id": "P1", "status": "authorized", "text": "Poppy parcel and contract plan",
                           "scope": "trial", "quote": case["quote"]}], "checks": [],
            }), encoding="utf-8")
            result = subprocess.run([sys.executable, "-I", "-S", str(args.runtime), "lookup",
                                     "--record", str(record), "--question", case["question"]],
                                    text=True, capture_output=True, check=True)
            if (result.returncode, result.stdout, result.stderr) != (case["exit_code"], case["stdout"], case["stderr"]):
                parser.error("CLI output changed for " + case["case"])
    print("Reproduced all five captured normal-lookup outputs.")


if __name__ == "__main__":
    main()
