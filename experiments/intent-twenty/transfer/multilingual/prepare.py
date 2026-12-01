"""Reproduce six masked MASSIVE packets and verify inputs before reader assignment."""
from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path
import unicodedata

ROOT = Path(__file__).resolve().parent
PLAN_PATH = ROOT / "preregistration.json"
PLAN = json.loads(PLAN_PATH.read_text())
SEED = PLAN["seed"]
CATALOG = PLAN["catalog"]
LOCALES = PLAN["source"]["locales"]
ARCHIVE = ROOT / "data/amazon-massive-dataset-1.1.tar.gz"
EXPECTED_ARCHIVE = "4cba5faa11c71437928e17cb1b9b3d8b8e727e7ea363a3a9a8045e19c0491577"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def tag(*terms):
    return hashlib.sha256("|".join((SEED, *terms)).encode("utf-8")).hexdigest()


def norm(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c if c.isalnum() else " " for c in text).split())


def source_path(locale):
    return ROOT / f"data/1.1/data/{locale}.jsonl"


def source_rows(locale):
    with source_path(locale).open(encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def freeze(path, value):
    data = (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()
    if path.exists() and path.read_bytes() != data:
        raise ValueError(f"refusing to change frozen file {path}")
    if not path.exists():
        path.write_bytes(data)


def main():
    assert digest(PLAN_PATH) == (ROOT / "PREREGISTRATION.sha256").read_text().split()[0]
    assert digest(ARCHIVE) == EXPECTED_ARCHIVE
    tests = {}
    seen_train_dev = {}
    inventory = {}
    for locale in LOCALES:
        rows = list(source_rows(locale))
        assert all(r["locale"] == locale for r in rows)
        assert len(rows) == len({str(r["id"]) for r in rows})
        tests[locale] = {str(r["id"]): r for r in rows if r["partition"] == "test"}
        seen_train_dev[locale] = {norm(r["utt"]) for r in rows if r["partition"] in ("train", "dev")}
        inventory[locale] = dict(sorted(collections.Counter(r["partition"] for r in rows).items()))
        assert inventory[locale] == {"dev": 2033, "test": 2974, "train": 11514}

    en_test = tests["en-US"]
    used = {l: set() for l in LOCALES}
    packets = {(l, p): [] for l in LOCALES for p in ("A", "B")}
    gold = []
    flow = {}
    for n, intent in enumerate(CATALOG):
        candidates = [i for i, r in en_test.items() if r["intent"] == intent]
        aligned = [i for i in candidates if all(
            tests[l].get(i, {}).get("intent") == intent and norm(tests[l][i]["utt"]) for l in LOCALES
        )]
        unique = [i for i in aligned if all(norm(tests[l][i]["utt"]) not in seen_train_dev[l] for l in LOCALES)]
        ordered = sorted(unique, key=lambda i: (tag("sample", intent, i), i))
        flow[intent] = {"english_test": len(candidates), "aligned": len(aligned), "no_train_dev_duplicate": len(unique)}
        rank = 0
        for i in ordered:
            if not all(norm(tests[l][i]["utt"]) not in used[l] for l in LOCALES):
                continue
            rank += 1
            p = ("A", "B", "A" if n < 4 else "B")[rank - 1]
            for locale in LOCALES:
                utt = tests[locale][i]["utt"]
                used[locale].add(norm(utt))
                blind = tag("blind", locale, i)[:12]
                packets[locale, p].append((tag("order", locale, i), {"id": blind, "utterance": utt}))
                gold.append({"id": blind, "source_id": i, "locale": locale, "packet": f"{locale}-{p}",
                             "intent": intent, "rank_within_intent": rank,
                             "selection_digest": tag("sample", intent, i)})
            if rank == 3:
                break
        assert rank == 3

    assert len(gold) == 72 and len({r["id"] for r in gold}) == 72
    assert len({r["source_id"] for r in gold}) == 24
    assert all(len(rows) == 12 for rows in packets.values())
    (ROOT / "packets").mkdir(exist_ok=True)
    for (locale, p), rows in packets.items():
        packet = {
            "instructions": "For each utterance choose exactly one action label from the catalog. Return a JSON array of 12 objects, each with the given id and your selected label under 'intent'.",
            "catalog": CATALOG,
            "items": [r for _, r in sorted(rows, key=lambda x: x[0])]
        }
        freeze(ROOT / f"packets/{locale}-{p}.json", packet)

    freeze(ROOT / "selection_manifest.json", {
        "plan_sha256": digest(PLAN_PATH),
        "archive_sha256": digest(ARCHIVE),
        "archive_bytes": ARCHIVE.stat().st_size,
        "license_and_source_sha256": {
            str(p.relative_to(ROOT)): digest(p) for p in [
                ROOT / "data/1.1/LICENSE", ROOT / "data/1.1/NOTICE.md", *(source_path(l) for l in LOCALES)
            ]
        },
        "split_counts": inventory,
        "eligibility_flow": flow,
        "gold": gold
    })
    names = ["preregistration.json", "prepare.py", "selection_manifest.json"]
    paths = [ROOT / n for n in names] + sorted((ROOT / "packets").glob("*.json"))
    checksums = "".join(f"{digest(p)}  {p.relative_to(ROOT)}\n" for p in paths)
    freeze_path = ROOT / "FROZEN.sha256"
    if freeze_path.exists():
        assert freeze_path.read_text() == checksums
    else:
        freeze_path.write_text(checksums)
    print("Frozen", len(packets), "packets and", len(gold), "rows.", "Manifest digest:", digest(ROOT / "selection_manifest.json"))


if __name__ == "__main__":
    main()
