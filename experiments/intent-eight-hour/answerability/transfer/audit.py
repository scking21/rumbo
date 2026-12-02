"""Recompute paired question-level scores and isolate any independent label disagreements."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def keyed(name):
    rows = [json.loads(s) for s in (HERE / name).read_bytes().splitlines()]
    by_id = {row["id"]: row for row in rows}
    assert len(rows) == len(by_id)
    return by_id


def audit():
    gold = keyed("key.jsonl")
    public = keyed("public.jsonl")
    second = keyed("auditor.jsonl")
    first = {v["id"]: v for v in json.loads((HERE / "first.json").read_bytes())["forecasts"]}
    assert gold.keys() == second.keys() == first.keys() == public.keys()
    pool = defaultdict(list)
    for i in gold:
        pool[public[i]["group"]].append(i)
    assert len(pool) == 16 and all(sorted(gold[i]["expected"] for i in pair) == ["review", "support"] for pair in pool.values())
    disputed = [i for i in sorted(gold) if second[i]["judgment"] != gold[i]["expected"]]
    counts = {}
    for mode in ("author_key", "only_agreed", "alternative_for_disputed"):
        r = Counter()
        for i in gold:
            expected = gold[i]["expected"]
            if i in disputed:
                if mode == "only_agreed":
                    continue
                if mode == "alternative_for_disputed":
                    expected = "support" if gold[i]["expected"] == "review" else "review"
            answers = (not first[i]["lookup_warning"], first[i]["model"]["margin"] > 0)
            base, mdl = (x == (expected == "support") for x in answers)
            r.update({"n": 1, "lookup_correct": int(base), "model_correct": int(mdl),
                      "model_only": int(mdl and not base), "lookup_only": int(base and not mdl)})
        counts[mode] = dict(r)
    return {"label_disagreements": disputed, "matched_labels": len(gold) - len(disputed), "sensitivity": counts,
            "auditor_sha256": hashlib.sha256((HERE / "auditor.jsonl").read_bytes()).hexdigest()}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
