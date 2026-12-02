"""Development only: original seeds and the eight previously exposed rewrites."""
import hashlib
import json
from pathlib import Path
from collections import Counter

from model import predict, parse, UnparsedRequest, _lane

ROOT = Path(_lane["__file__"]).resolve().parents[2]


def evaluate(name, items):
    counts = Counter()
    for family, public, expected in items:
        try:
            actual = predict(public)
        except UnparsedRequest as exc:
            actual = {"unparsed": str(exc)}
        counts["total"] += 1
        if actual == expected:
            counts["exact"] += 1
        elif counts["miss"] < 4:
            print(family, public["request"], actual, expected)
        counts["miss"] += actual != expected
    print(name, dict(counts))
    return counts


def source_cases():
    for seed in range(3000):
        public, intent, family = _lane["make_case"](seed)
        parsed = parse(public)
        assert (parsed.count, parsed.minimum, parsed.global_cut, parsed.ties, parsed.track, parsed.field, parsed.high) == intent
        yield family, public, _lane["gold"](public, intent)


def transfer_cases():
    folder = ROOT / "transfer"
    source = json.loads((folder / "packets/02_topk.json").read_text())
    rewrites = {r["token"]: r["rewritten"] for r in map(json.loads, (folder / "returns/02_topk.jsonl").read_text().splitlines())}
    expected = {r["token"]: r["gold"] for r in map(json.loads, (folder / "predictions.jsonl").read_text().splitlines()) if r["lane"] == "02_topk"}
    for item in source:
        token = item["token"]
        yield token, {**item["material"], "request": rewrites[token]}, expected[token]


def hand():
    public = {"slots": 3, "proposals": [
        {"id": name, "track": group, "reach": score, "submission": num}
        for name, group, score, num in (("A", "health", 90, 3), ("B", "mobility", 95, 2),
                                         ("C", "health", 80, 4), ("D", "health", 80, 1))]}
    tests = [
        ("Pick the top two overall by reach. Then discard everything outside health.", {"action": "select", "ids": ["A"]}),
        ("Sort all tracks by reach, then take the top two health proposals. Earliest submission wins any tie.", {"action": "select", "ids": ["A", "D"]}),
        ("Take the first two from health by reach. With equal scores, whoever arrived last wins.", {"action": "select", "ids": ["A", "C"]}),
        ("From health pick two with the widest reach. Keep the whole cutoff tie intact.", {"action": "select", "ids": ["A", "C", "D"]}),
        ("From health pick two with the widest reach.", {"action": "ask_tie", "ids": ["C", "D"]}),
        ("From health we need at least twenty-one for reach.", {"action": "report_shortfall", "required": 21, "available": 3}),
        ("We have room for three, but choose one health entry by reach.", {"action": "select", "ids": ["A"]}),
        ("From health, take up to zero by highest reach.", {"action": "select", "ids": []}),
    ]
    for request, expected in tests:
        assert predict({**public, "request": request}) == expected, request
    invalid = ("Take two from health.", "Pick health entries by widest reach.", "Give me two health or mobility proposals by reach.",
               "Find two health proposals by reach. Break ties by alphabetical order.",
               "Choose at least two but at most four health entries by reach.")
    for request in invalid:
        try:
            predict({**public, "request": request})
        except UnparsedRequest:
            continue
        raise AssertionError(request)
    print("hand", len(tests), "outcomes and", len(invalid), "explicit failures")


if __name__ == "__main__":
    hand()
    assert evaluate("source development", source_cases())["exact"] == 3000
    assert evaluate("exposed rewrite development", transfer_cases())["exact"] == 8
    print("model", hashlib.sha256(Path(__file__).with_name("model.py").read_bytes()).hexdigest())
