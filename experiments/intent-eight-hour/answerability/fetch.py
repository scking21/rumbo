"""Fetch the three public inference inputs into an external cache."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

MODEL = "optimum/roberta-base-squad2"
REV = "db07770d7fa024df076e60947b445b0b3290f8eb"
PREFIX = f"https://huggingface.co/{MODEL}/resolve/{REV}/"
URLS = {"model.onnx": PREFIX + "model.onnx", "tokenizer.json": PREFIX + "tokenizer.json",
        "dev-v2.0.json": "https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v2.0.json"}
MODEL_HASH = "204a84036a76ec7dafad3a4613f9425316b0308d77ad88326795fef6eb64b718"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(cache):
    cache.mkdir(parents=True, exist_ok=True)
    expected_path = Path(__file__).with_name("inputs.json")
    expected = json.loads(expected_path.read_bytes()) if expected_path.exists() else {}
    result = {}
    for name, url in URLS.items():
        path = cache / name
        if not path.exists():
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as f:
                pending = Path(f.name)
                try:
                    with urlopen(Request(url, headers={"User-Agent": "Rumbo-research"}), timeout=90) as remote:
                        for chunk in iter(lambda: remote.read(1 << 20), b""):
                            f.write(chunk)
                except BaseException:
                    pending.unlink(missing_ok=True)
                    raise
            pending.replace(path)
        actual = sha(path)
        if name == "model.onnx" and actual != MODEL_HASH:
            raise ValueError("Downloaded model differs from the published LFS object")
        result[name] = {"url": url, "sha256": actual, "bytes": path.stat().st_size}
        if expected and result[name] != expected[name]:
            raise ValueError(f"Input checksum mismatch for {name}")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(fetch(args.cache), indent=2, sort_keys=True))
