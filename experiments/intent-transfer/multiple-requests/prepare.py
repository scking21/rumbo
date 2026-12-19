"""Reconstruct the offline analysis inputs from hash-verified primary-source files."""
import argparse
import gzip
import hashlib
import itertools
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVISION = "6a4b26bef10abd626ef37f5c2bc16e18ca31762f"
BASE = f"https://raw.githubusercontent.com/LooperXX/AGIF/{REVISION}"
HASHES = {
    "train": "bd05f8c6013a5df853f821124acafd0cf5eda272ddbb904ed075111efe51a4bc",
    "dev": "cadd26a93d5c19dde8e35aca9d37c68a343f628ffbe0515a8e6a47f34bc6c7a9",
    "test": "dcc6eaff01d939ac749745b0b49066e675159e571ebe7296d70a615d89d7ea0f",
    "snips-train": "1ed0740a72ac9912190060b65d2c494eab54fd233fefef90ed2f3dd16d2b02fa",
    "snips-dev": "6010bd24e8862302652ae06d81eadbf77463fb9f6f5272cf4b91e3151ddff6f1",
    "snips-test": "e19490e45c062755db59cb09fbe161755c346bd5152aec8961b52f6762f8afa3",
}
HELD = [
    ["AddToPlaylist", "PlayMusic"],
    ["GetWeather", "SearchScreeningEvent"],
    ["BookRestaurant", "RateBook"],
]
BOUNDARY = re.compile(r" (and then|and also|and|,) ")


def stable_json(path, value, compressed=False):
    if compressed:
        data = (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with path.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", mtime=0, fileobj=raw) as zipped:
            zipped.write(data)
    else:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_source(cache, name):
    path = cache / (name + ".txt")
    if not path.exists():
        folder = "SNIPS" if name.startswith("snips-") else "MixSNIPS_clean"
        upstream = name.removeprefix("snips-")
        data = urllib.request.urlopen(f"{BASE}/data/{folder}/{upstream}.txt", timeout=60).read()
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != HASHES[name]:
        raise ValueError(f"Source hash mismatch for {name}")
    if not path.exists():
        path.write_bytes(data)
    for index, block in enumerate(data.decode("utf-8").strip().split("\n\n"), 1):
        lines = block.splitlines()
        words = " ".join(line.rsplit(" ", 1)[0] for line in lines[:-1])
        yield f"{name}/{index:05d}", words, lines[-1].split("#")


def decompositions(text, labels, atoms):
    if len(labels) == 1:
        if text in atoms and atoms[text]["label"] == labels[0]:
            yield [text], []
        return
    for match in BOUNDARY.finditer(text):
        first = text[:match.start()]
        if first in atoms and atoms[first]["label"] == labels[0]:
            for rest, joins in decompositions(text[match.end():], labels[1:], atoms):
                yield [first, *rest], [match.group(1), *joins]


def components(rows):
    return {component for row in rows for component in row["atoms"]}


def rebuild(cache, out):
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    atoms = {}
    for split in ("train", "dev", "test"):
        for source, text, labels in read_source(cache, "snips-" + split):
            atom = atoms.setdefault(text, {"label": labels[0], "sources": []})
            assert atom["label"] == labels[0] and len(labels) == 1
            atom["sources"].append(source)
    atom_ids = {text: hashlib.sha256(text.encode()).hexdigest()[:16] for text in atoms}
    assert len(set(atom_ids.values())) == len(atoms)
    official = {}
    sorted_labels = 0
    for split in ("train", "dev", "test"):
        rows = []
        for row_id, text, labels in read_source(cache, split):
            choices = list(decompositions(text, labels, atoms))
            assert len(choices) == 1, (row_id, len(choices))
            parts, joins = choices[0]
            assert " ".join(itertools.chain.from_iterable(zip(parts, [*joins, ""]))).strip() == text
            rows.append({"id": row_id, "atoms": [atom_ids[s] for s in parts], "joins": joins, "labels": labels})
            sorted_labels += int(labels == sorted(labels))
        official[split] = rows
    test = official["test"]
    test_atoms = components(test)
    dev_clear = [r for r in official["dev"] if test_atoms.isdisjoint(r["atoms"])]
    dev = [r for r in dev_clear if not any(set(pair) <= set(r["labels"]) for pair in HELD)]
    seen = test_atoms | components(dev)
    single = [r for r in official["train"] if len(r["atoms"]) == 1]
    train = [r for r in single if seen.isdisjoint(r["atoms"])]
    sets = [components(rows) for rows in (train, dev, test)]
    assert all(not a & b for a, b in itertools.combinations(sets, 2))
    needed = set.union(*sets)
    packaged = {
        key: {"text": s, **atoms[s]} for s, key in atom_ids.items() if key in needed
    }
    stable_json(out / "inputs.json.gz", {"atoms": packaged, "train": train, "dev": dev, "test": test}, True)
    audit = {
        "revision": REVISION, "source_sha256": HASHES, "held_pairs": HELD,
        "official_counts": {k: len(rs) for k, rs in official.items()},
        "rows_uniquely_reconstructed": sum(len(rs) for rs in official.values()),
        "alphabetically_ordered_labels": sorted_labels,
        "original_atomic_unique_texts": len(atoms), "eligible_training_singletons": len(single),
        "training_removed_for_component_overlap": len(single) - len(train),
        "dev_removed_for_test_component_overlap": len(official["dev"]) - len(dev_clear),
        "dev_removed_for_reserved_pairs_after_dedup": len(dev_clear) - len(dev),
        "model_split_rows": {k: len(rs) for k, rs in zip(("train", "dev", "test"), (train, dev, test))},
        "unique_component_text_per_model_split": dict(zip(("train", "dev", "test"), map(len, sets))),
        "component_intersections": {f"{a}/{b}": len(x & y) for (a,x),(b,y) in itertools.combinations(zip(("train","dev","test"),sets),2)},
        "official_test_multiplicity": dict(Counter(len(r["labels"]) for r in test)),
        "test_rows_with_reserved_pair": sum(any(set(pair) <= set(r["labels"]) for pair in HELD) for r in test),
    }
    stable_json(out / "split-audit.json", audit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    rebuild(args.cache, args.out)
