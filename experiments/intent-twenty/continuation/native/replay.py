"""Verify frozen inputs, rebuild masked packets, and replay grading from first responses."""
import filecmp
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

here=Path(__file__).resolve().parent

def check(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise SystemExit(f"Hash mismatch: {path}")

def run(script, *arguments):
    subprocess.run([sys.executable,str(here/script),*map(str,arguments)],check=True)

def compare(a,b):
    if not filecmp.cmp(a,b,shallow=False):
        raise SystemExit(f"Replay differs: {a}, {b}")

for name,digest in json.loads((here/"protocol-freeze.json").read_text())["files"].items():
    check(here/name,digest)
for origin in ("a","b"):
    folder=here/"inputs"/origin
    hashes=json.loads((folder/"freeze.json").read_text())["sha256"]
    for name in ("public.jsonl","key.jsonl"):
        check(folder/name,hashes[name])

with tempfile.TemporaryDirectory() as tmp:
    coll=Path(tmp)/"collection"
    run("build_packets.py",here/"inputs/a/public.jsonl",here/"inputs/b/public.jsonl",coll)
    frozen=here/"collection"
    for path in sorted(coll.rglob("*")):
        if path.is_file():
            compare(path,frozen/path.relative_to(coll))
    shutil.copytree(frozen/"receipts",coll/"receipts")
    shutil.copyfile(frozen/"receipts-sealed.json",coll/"receipts-sealed.json")
    output=Path(tmp)/"scored"
    run("score.py",coll,here/"inputs/a/key.jsonl",here/"inputs/b/key.jsonl",output)
    for path in sorted(output.iterdir()):
        compare(path,here/"scored"/path.name)
print("Public inputs, keys, packets, assignments, first-response hashes, and scored files verified.")
