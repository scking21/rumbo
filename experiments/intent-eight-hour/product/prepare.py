"""Reconstruct and verify the frozen candidate in a fresh output directory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


BUNDLE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Local Rumbo clone containing the frozen base")
    parser.add_argument("--out", type=Path, required=True, help="New directory to hold the verified files")
    args = parser.parse_args()
    pin = json.loads((BUNDLE / "freeze.json").read_bytes())
    patch = (BUNDLE / "candidate.patch").read_bytes()
    if sha(patch) != pin["patch_sha256"]:
        parser.error("Candidate patch differs from its freeze")

    with tempfile.TemporaryDirectory(prefix="rumbo-frozen-product-") as folder:
        tree = Path(folder)
        for name in pin["files"]:
            source = subprocess.check_output(["git", "-C", args.repo, "show", pin["base"] + ":" + name])
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source)
        subprocess.run(["git", "apply", "--no-index", "-"], input=patch, cwd=tree, check=True)
        for name, expected in pin["files"].items():
            if sha((tree / name).read_bytes()) != expected:
                parser.error("Frozen product bytes differ for " + name)
        shutil.copytree(tree, args.out)
    print(args.out / "rumbo/scripts/record.py")


if __name__ == "__main__":
    main()
