"""Compare sealed edit outcomes with the separately frozen expected states."""
import argparse
from collections import Counter, defaultdict
import json
import statistics

from prepare import HERE, dump, emit, gather, sha
from state import validated


def packed_rows(plan):
    return {row[0]: row[1:] for row in plan["rows"]}


def changes(initial, wanted, actual):
    left, gold, right = map(packed_rows, (initial, wanted, actual))
    changed = needed = collateral = stable = protected = preserved = 0
    missing = object()
    for task in left.keys() | gold.keys() | right.keys():
        a = [task in left, *left.get(task, [missing]*4)]
        b = [task in gold, *gold.get(task, [missing]*4)]
        c = [task in right, *right.get(task, [missing]*4)]
        for x,y,z in zip(a,b,c):
            if x != y:
                needed += 1
                changed += y == z
            else:
                stable += 1
                collateral += z != y
        if task in left and task in gold and left[task] == gold[task]:
            protected += 1
            preserved += right.get(task) == gold[task]
    return {"required_cells": needed, "correct_required_cells": changed, "all_required_cells": needed == changed,
            "unchanged_cells": stable, "collateral_cells": collateral, "rows_to_preserve": protected,
            "preserved_unchanged_rows": preserved}


def marks(initial, wanted, actual, accepted):
    stat = changes(initial, wanted, actual)
    return dict(stat, exact=accepted and wanted == actual, next_correct=wanted["next"] == actual["next"],
                needed_stop=wanted["next"] == "STOP", actual_stop=actual["next"] == "STOP",
                needed_replacements=sorted(r[0] for r in wanted["rows"] if r[4] == "replaced" and r not in initial["rows"]),
                actual_replacements=sorted(r[0] for r in actual["rows"] if r[4] == "replaced" and r not in initial["rows"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("capture", "replay"))
    args = ap.parse_args()
    bank, keys = gather()
    by_base = {b["base"]: b for b in bank}
    refs = json.loads((HERE/"design/assignment.json").read_bytes())
    actions_raw = (HERE/"evidence/actions.jsonl").read_bytes()
    seal = json.loads((HERE/"evidence/action-seal.json").read_bytes())
    assert seal["actions_sha256"] == sha(actions_raw)
    rows = []
    for action in (json.loads(s) for s in actions_raw.splitlines()):
        ref = refs[action["case"]]
        p = by_base[ref["base"]]
        expected = validated(keys[p["base"]]["expected"][ref["variant"]]["plan"], p["catalog"], p["owners"])
        trial = action["trial"]
        rows.append({"case": action["case"], "arm": action["desk"].split("-")[0], "base": p["base"],
                     "family": p["family"], "variant": ref["variant"], "accepted": trial["accepted"], "bytes": trial["bytes"],
                     "why": keys[p["base"]]["expected"][ref["variant"]]["why"],
                     **marks(action["initial"], expected, trial["state"], trial["accepted"])})
        if action["desk"].startswith("full"):
            rows.append({"case": action["case"], "arm":"scripted-no-change", "base":p["base"], "family":p["family"],
                         "variant":ref["variant"],"accepted":True,"bytes":0,
                         **marks(action["initial"], expected, action["initial"], True)})
    total = {}
    per_family = defaultdict(dict)
    for arm in ("full","patch","scripted-no-change"):
        group = [r for r in rows if r["arm"]==arm]
        counts = {field:sum(r[field] for r in group) for field in ("accepted","exact","next_correct","all_required_cells",
                      "required_cells","correct_required_cells","collateral_cells","unchanged_cells","rows_to_preserve","preserved_unchanged_rows")}
        counts.update(cases=len(group), cases_with_collateral=sum(r["collateral_cells"]>0 for r in group),
                     pairs_both_exact=sum(all(r["exact"] for r in group if r["base"]==b) for b in by_base),
                     true_stops=sum(r["needed_stop"] for r in group), followed_true_stops=sum(r["needed_stop"] and r["actual_stop"] for r in group),
                     false_stops=sum(not r["needed_stop"] and r["actual_stop"] for r in group),
                     true_replacement_cases=sum(bool(r["needed_replacements"]) for r in group),
                     followed_true_replacements=sum(bool(r["needed_replacements"]) and r["actual_replacements"]==r["needed_replacements"] for r in group),
                     false_replacement_cases=sum(bool(set(r["actual_replacements"])-set(r["needed_replacements"])) for r in group),
                     min_bytes=min(r["bytes"] for r in group),median_bytes=statistics.median(r["bytes"] for r in group),max_bytes=max(r["bytes"] for r in group))
        total[arm]=counts
        for family in {r["family"] for r in group}:
            part=[r for r in group if r["family"]==family]
            per_family[family][arm]=[sum(r["exact"] for r in part),len(part)]
    paired=Counter()
    for k in refs:
        truth={r["arm"]:r["exact"] for r in rows if r["case"]==k}
        paired["both_exact" if truth["full"] and truth["patch"] else "both_missed" if not truth["full"] and not truth["patch"]
               else "full_only" if truth["full"] else "patch_only"]+=1
    summary={"by_arm":total,"family_exact":per_family,"paired":paired}
    emit(HERE/"evidence/graded.json",dump(rows),args.mode)
    emit(HERE/"evidence/summary.json",dump(summary),args.mode)
    print(json.dumps(total,sort_keys=True))


if __name__ == "__main__":
    main()
