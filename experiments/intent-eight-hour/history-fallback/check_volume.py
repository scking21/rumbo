"""Independently reconstruct all six policies and enumerate the matched-volume null."""
import argparse
import hashlib
import json
from collections import Counter
from math import comb
from pathlib import Path


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def audit(loc):
    rows = read(loc / "rows.jsonl")
    logged = read(loc / "decisions.jsonl")
    summary = json.loads((loc / "summary.json").read_text())
    if len(rows) != len(logged) or len({r["dialogue"] for r in rows}) != len(rows):
        raise ValueError("Unpaired or repeated dialogue")
    eligible = {}
    approved = set()
    attributed = set()
    for row in rows:
        views = row["views"]
        a, b, c = (views[v] for v in ("preceding", "recent", "user_only"))
        if not a["answer"] and b["answer"]:
            eligible[row["id"]] = int(b["exact"]) - int(a["exact"])
            if b["in_user"]:
                attributed.add(row["id"])
                if c["answer"] and b["normalized"] and b["normalized"] == c["normalized"]:
                    approved.add(row["id"])
    ranked = sorted(eligible, key=lambda uid: hashlib.sha256(("fallback-control-v1|" + uid).encode()).digest())
    control = set(ranked[:len(approved)])
    tables = {}
    for row, saved in zip(rows, logged, strict=True):
        uid = row["id"]
        if uid != saved["id"]:
            raise ValueError("Decision order differs")
        for arm, flag in {"latest": False, "six_turns": True, "unrestricted": uid in eligible,
                          "attributed": uid in attributed, "agreement": uid in approved,
                          "volume_control": uid in control}.items():
            view = "recent" if flag else "preceding"
            if saved["view_by_policy"][arm] != view:
                raise ValueError("Routed view differs")
            obs = row["views"][view]
            for key in ("all", row["stratum"]):
                counts = tables.setdefault((key, arm), Counter())
                counts["exact"] += int(obs["exact"])
                counts["incorrect_concrete"] += int(obs["answer"] and not obs["exact"])
                counts["missed_known"] += int(row["known"] and not obs["answer"])
                counts["used_six_turns"] += int(flag)
                counts["units"] += 1
    for (key, arm), counts in tables.items():
        if counts != summary["counts"][key][arm]:
            raise ValueError(f"Policy totals differ for {key}/{arm}")
    changes = Counter(eligible.values())
    size = len(approved)
    weighted = Counter()
    for wins in range(min(size, changes[1]) + 1):
        for losses in range(min(size - wins, changes[-1]) + 1):
            neutral = size - wins - losses
            if neutral <= changes[0]:
                weighted[wins - losses] += comb(changes[1], wins) * comb(changes[-1], losses) * comb(changes[0], neutral)
    total = sum(weighted.values())
    if total != comb(len(eligible), size):
        raise ValueError("Missing random subsets")
    observed = sum(eligible[uid] for uid in approved)
    tail = sum(w for delta, w in weighted.items() if delta >= observed)
    return {"independently_verified_policy_decisions": len(rows)*6, "verified_count_tables": len(tables),
            "fallback_candidates": len(eligible), "accepted": size, "candidate_effect_counts": dict(changes),
            "observed_net_exact_gain": observed, "subsets_at_least_observed": str(tail),
            "possible_subsets": str(total), "fraction_at_least_observed": tail/total,
            "expected_net_under_random_filter": sum(k*v for k,v in weighted.items())/total}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.results), sort_keys=True, indent=2))
