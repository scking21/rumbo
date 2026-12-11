"""Load immutable public inputs into a caller-supplied private cache."""

import csv
import hashlib
import json
import re
import urllib.request
from pathlib import Path

CLARIQ = "46885a544581a0af8aff0681d29e4971807e2912"
MINILM = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DATA = f"https://raw.githubusercontent.com/aliannejadi/ClariQ/{CLARIQ}/data/"
MODEL = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{MINILM}/"
FILES = {
    "train.tsv": (DATA, "git", "f000cf2340b935c58d01fe7f932020f8e8cfa1b0"),
    "dev.tsv": (DATA, "git", "f110eaff00fcdc32ae6e558f7e4161da96dc429c"),
    "test.tsv": (DATA, "git", "66dceb6dd89137aef817686bed5a239bf1810ba0"),
    "test_with_labels.tsv": (DATA, "git", "9492ea784f2dfae26ee3c81cb501446097883dc9"),
    "model.onnx": (MODEL + "onnx/", "sha256", "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452"),
    "tokenizer.json": (MODEL, "sha256", "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
}


def input_file(cache, name):
    base, method, expected = FILES[name]
    path = Path(cache) / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(base + name, timeout=90) as response:
            data = response.read()
    else:
        data = path.read_bytes()
    if method == "git":
        digest = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    else:
        digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError(f"Digest mismatch for {name}: {digest}")
    if not path.exists():
        path.write_bytes(data)
    return path


def read_topics(cache, name):
    path = input_file(cache, name)
    topics = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            topic_id = int(row["topic_id"])
            request = row.get("initial_request", row.get("initial request"))
            if not request:
                raise ValueError(f"Missing request in {name}: {topic_id}")
            label = int(row["clarification_need"]) if "clarification_need" in row else None
            if label is not None and label not in (1, 2, 3, 4):
                raise ValueError(f"Unexpected class in {name}: {topic_id}")
            item = dict(id=topic_id, request=request, label=label)
            if topic_id in topics and topics[topic_id] != item:
                raise ValueError(f"Conflicting rows in {name}: {topic_id}")
            topics[topic_id] = item
    return [topics[key] for key in sorted(topics)]


def words(request):
    return re.findall(r"[^\W_]+", request.casefold())


def get_splits(cache):
    seen_ids, seen_requests = set(), set()
    splits, removed = [], {}
    for name in ("train.tsv", "dev.tsv", "test.tsv"):
        topics = read_topics(cache, name)
        overlap_ids = seen_ids & {t["id"] for t in topics}
        if overlap_ids:
            raise ValueError(f"Official split ID overlap: {overlap_ids}")
        keep, removed[name] = [], []
        for topic in topics:
            key = tuple(words(topic["request"]))
            if key in seen_requests:
                removed[name].append(topic["id"])
            else:
                keep.append(topic)
        seen_ids.update(t["id"] for t in topics)
        seen_requests.update(tuple(words(t["request"])) for t in topics)
        splits.append(keep)
    return *splits, removed


def opaque(topic_id):
    return hashlib.sha256(f"ext-transfer-274901:{topic_id}".encode()).hexdigest()[:12]


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_labels(cache, expected):
    expected_requests = {topic["id"]: topic["request"] for topic in expected}
    labels, variants = {}, {}
    with input_file(cache, "test_with_labels.tsv").open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            key, label = int(row["topic_id"]), int(row["clarification_need"])
            if label not in (1, 2, 3, 4) or (key in labels and labels[key] != label):
                raise ValueError(f"Conflicting test label for {key}")
            labels[key] = label
            variants.setdefault(key, set()).add(row["initial_request"])
    if set(labels) != set(expected_requests):
        raise ValueError("Labeled and unlabeled test topic IDs differ")
    if any(expected_requests[key] not in seen for key, seen in variants.items()):
        raise ValueError("A canonical test request is absent from the labeled input")
    return labels, {str(key): len(seen) for key, seen in sorted(variants.items()) if len(seen) > 1}
