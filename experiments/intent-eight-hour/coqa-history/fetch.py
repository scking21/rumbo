"""Fetch source and model assets into an external cache and verify their fingerprints."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import urllib.request

HERE=Path(__file__).resolve().parent


def check(cache,assets,fetch=False):
    cache.mkdir(parents=True,exist_ok=True)
    for name,meta in assets.items():
        path=cache/name
        if not path.exists() and fetch:
            temp=cache/(name+".part")
            with urllib.request.urlopen(meta["url"],timeout=180) as src,temp.open("wb") as out:
                while piece:=src.read(1<<20):
                    out.write(piece)
            with temp.open("rb") as f:
                valid=temp.stat().st_size==meta["bytes"] and hashlib.file_digest(f,"sha256").hexdigest()==meta["sha256"]
            if not valid:
                raise ValueError("Remote checksum mismatch: "+name)
            temp.replace(path)
        with path.open("rb") as f:
            if path.stat().st_size!=meta["bytes"] or hashlib.file_digest(f,"sha256").hexdigest()!=meta["sha256"]:
                raise ValueError("Input checksum mismatch: "+name)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--data-dir",type=Path,required=True)
    p.add_argument("--model-dir",type=Path,required=True)
    opts=p.parse_args()
    specs=json.loads((HERE/"assets.json").read_bytes())
    check(opts.data_dir,specs["data"],True)
    check(opts.model_dir,specs["model"],True)
