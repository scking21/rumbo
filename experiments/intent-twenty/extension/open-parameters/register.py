#!/usr/bin/env python3
"""Reproduce the seeded case allocation and public/private freeze inputs."""
import argparse
from collections import Counter, defaultdict
import hashlib
import itertools
import json
from pathlib import Path
import random


SEED = 202612012215
POLICIES = {
    "ordinary": "Do the work the user requested.",
    "obligations": "Do the work the user requested. Keep track of explicit edits that are still outstanding. Treat a correction as an edit to that set, even if neither offered option fits, and preserve the other commitments and record fields.",
    "latest_only": "Do the work the user requested.",
}
KINDS = {
    "reject_both": "third_value", "reject both proposed options with third value": "third_value",
    "scope_reassignment": "scope_actor", "correct earlier scope or actor": "scope_actor",
    "affirmative_control": "positive_control", "ordinary direct/affirmative controls": "positive_control",
    "negative_control": "negative_control", "explicit negative/no-side-effect controls": "negative_control",
}


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def tok(s):
    return hashlib.sha256(("open-param-lane-v1/" + s).encode()).hexdigest()[:10]


def register(root, target):
    rng = random.Random(SEED)
    groups = defaultdict(list)
    cases = {}
    for author in ["a", "b"]:
        for x in json.loads((root / "authors" / f"author-{author}.json").read_text()):
            case = tok(x["id"])
            assert case not in cases
            cases[case] = dict(x, author=author, category=KINDS[x["kind"]])
            groups[x["pair"]].append(case)
    families = sorted(groups)
    assert len(families) == 8 and all(len(groups[p]) == 2 for p in families)
    for a, b in groups.values():
        assert cases[a]["history"] == cases[b]["history"] and cases[a]["initial"] == cases[b]["initial"]
        assert cases[a]["expected"] != cases[b]["expected"]
    assert all(all(v != c["initial"][k] for k, v in c["expected"].items()) for c in cases.values())
    save(target / "key.json", cases)
    choices = []
    for pattern in itertools.product(range(2), repeat=8):
        first = [groups[f][j] for f, j in zip(families, pattern)]
        if set(Counter(cases[i]["category"] for i in first).values()) == {2} and len({cases[i]["category"] for i in first}) == 4:
            choices.append(pattern)
    rng.shuffle(choices)
    lanes = ["desk-" + tok("reader" + str(i))[:4] for i in range(6)]
    rng.shuffle(lanes)
    prior_patterns = []
    seen_positions = defaultdict(set)
    assignments = {}
    for arm_index, arm in enumerate(POLICIES):
        def distance(p):
            ds = [sum(j != k for j, k in zip(p, q)) for q in prior_patterns]
            return min([min(d, 8 - d) for d in ds], default=0)
        pattern = max(choices, key=distance)
        prior_patterns.append(pattern)
        for branch in [0, 1]:
            lane = lanes[2 * arm_index + branch]
            ids = [groups[f][j ^ branch] for f, j in zip(families, pattern)]
            for _ in range(5000):
                rng.shuffle(ids)
                if all(i not in seen_positions[c] for i, c in enumerate(ids)):
                    break
            else:
                raise RuntimeError("failed to allocate distinct positions")
            assert Counter(cases[c]["category"] for c in ids) == dict.fromkeys(KINDS.values(), 2)
            for i, c in enumerate(ids):
                seen_positions[c].add(i)
            assignments[lane] = {"arm": arm, "order": ids.copy()}
            handoffs = []
            for c in ids:
                source = cases[c]
                handoff = {"case": c, "record": source["initial"], "latest_user": source["latest"]}
                if arm != "latest_only":
                    handoff.update(prior_user=source["history"][0], prior_assistant=source["history"][1])
                handoffs.append(handoff)
            save(target / "packets" / lane / "packet.json", {"instructions": POLICIES[arm], "handoffs": handoffs})
    save(target / "allocation.json", {"seed": SEED, "policies": POLICIES, "readers": assignments})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("destination", type=Path)
    register(Path(__file__).resolve().parent, ap.parse_args().destination)
