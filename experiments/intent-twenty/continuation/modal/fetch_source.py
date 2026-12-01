"""Fetch the pinned upstream bytes once and validate integrity before storing them."""
import argparse
import hashlib
import urllib.request
from pathlib import Path
from sampling import SOURCE_HASH, SOURCE_URL

parser=argparse.ArgumentParser()
parser.add_argument("destination",type=Path)
args=parser.parse_args()
if args.destination.exists():
    if hashlib.sha256(args.destination.read_bytes()).hexdigest()!=SOURCE_HASH:
        raise SystemExit("Existing destination has unexpected bytes")
else:
    with urllib.request.urlopen(SOURCE_URL,timeout=45) as response:
        data=response.read()
    if hashlib.sha256(data).hexdigest()!=SOURCE_HASH:
        raise SystemExit("Downloaded upstream hash mismatch")
    with args.destination.open("xb") as stream:
        stream.write(data)
print(f"Verified upstream SHA-256 {SOURCE_HASH}")
