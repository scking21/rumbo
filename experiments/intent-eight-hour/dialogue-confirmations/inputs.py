"""Download exact official SGD shards to a caller-managed private cache."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request

HERE=Path(__file__).resolve().parent
SOURCE=json.loads((HERE/"sources.json").read_text())
BASE="https://raw.githubusercontent.com/google-research-datasets/dstc8-schema-guided-dialogue/"+SOURCE["upstream_commit"]+"/"


def prepare(cache):
    def fetch(pair):
        name,info=pair
        target=cache/name
        if target.exists():
            data=target.read_bytes()
        else:
            with urllib.request.urlopen(BASE+name,timeout=90) as response:
                data=response.read()
        actual=hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
        if len(data)!=info["bytes"] or actual!=info["git_blob"]:
            raise ValueError(f"SGD source mismatch for {name}")
        if not target.exists():
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(fetch,SOURCE["files"].items()))


def dialogues(cache,split):
    for name in sorted(SOURCE["files"]):
        if name.startswith(split+"/dialogues_"):
            yield from json.loads((cache/name).read_bytes())


def write(file,data):
    file.parent.mkdir(parents=True,exist_ok=True)
    file.write_text(json.dumps(data,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+"\n")


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    prepare(p.parse_args().cache)
