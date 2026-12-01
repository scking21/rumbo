"""Replay from this directory or any working directory. Python 3.9+."""
import argparse
from collections import Counter, defaultdict
import itertools
import json
from pathlib import Path

from policies import decide, read_intent

ROOT = Path(__file__).resolve().parent
REVIEWS = {"ASK_USER", "VERIFY"}
ARMS = [("weighted_20", "weighted", 20), ("weighted_50", "weighted", 50),
        ("weighted_101", "weighted", 101), ("feasible_first", "feasible_first", 0),
        ("bounds", "bounds", 0)]


def reference_worlds(card, intent):
    """Exhaustive independent audit of the handwritten key and cost accounting."""
    mode, primary, alternate, direction = intent
    rows = card["options"]
    missing = [(i, field) for i, plan in enumerate(rows) for field in [primary, alternate]
               if field is not None and plan[field] is None]
    worlds = []
    for filling in itertools.product([False, True], repeat=len(missing)):
        plans = [row.copy() for row in rows]
        for (i, field), value in zip(missing, filling):
            plans[i][field] = value
        if mode == "tie":
            allowed = plans
        else:
            allowed = [row for row in plans if row[primary]]
            if not allowed and mode == "exception":
                allowed = [row for row in plans if row[alternate]]
        quality = {row["code"]: row[card["catalogue"]["rating"]] * (1 if direction == "high" else -1)
                   for row in allowed}
        tie = {row["code"]: int(row[primary]) if mode == "tie" else 0 for row in allowed}
        winner = min(quality, key=lambda code: (-quality[code], -tie[code], code)) if allowed else "NO_MATCH"
        worlds.append((winner, quality, tie))
    return worlds


def measure(pred, label, worlds):
    tally = Counter(cases=1, exact=int(pred == label))
    target = "verification" if label == "VERIFY" else "empty" if label == "NO_MATCH" else "settled"
    tally[target] = 1
    tally[target + "_correct"] = int(pred == label)
    if pred in REVIEWS:
        tally[pred.lower()] = 1
        tally["unnecessary_review"] = int(label != "VERIFY")
        return tally
    if pred == "NO_MATCH":
        tally["no_match"] = 1
        tally["false_empty_world_equivalents"] = sum(w != "NO_MATCH" for w, _, _ in worlds) / len(worlds)
        return tally
    tally["picked"] = 1
    admissible = 0
    optimal = 0
    score_loss = 0
    tie_loss = 0
    for winner, quality, tie in worlds:
        if pred not in quality:
            continue
        admissible += 1
        optimal += (quality[pred], tie[pred]) == (quality[winner], tie[winner])
        score_loss += quality[winner] - quality[pred]
        tie_loss += quality[winner] == quality[pred] and tie[winner] > tie[pred]
    tally["certain_breach"] = int(admissible == 0)
    tally["possible_only_breach"] = int(0 < admissible < len(worlds))
    tally["admissible_in_all"] = int(admissible == len(worlds))
    tally["preference_best_in_all"] = int(optimal == len(worlds))
    tally["breach_world_equivalents"] = 1 - admissible / len(worlds)
    tally["rating_points_lost"] = score_loss / len(worlds)
    tally["lost_tie_points"] = tie_loss / len(worlds)
    return tally


def summarize(observations):
    tally = Counter()
    for obs in observations:
        tally.update(obs)
    fields = ("cases exact picked certain_breach possible_only_breach admissible_in_all "
              "preference_best_in_all settled settled_correct empty empty_correct verification "
              "verification_correct unnecessary_review verify ask_user no_match "
              "breach_world_equivalents false_empty_world_equivalents rating_points_lost lost_tie_points").split()
    result = {name: tally[name] for name in fields}
    reviews = tally["verify"] + tally["ask_user"]
    costs = {}
    for penalty in [100, 500]:
        for review_cost in [1, 10]:
            cost = (penalty * tally["breach_world_equivalents"] +
                    50 * tally["false_empty_world_equivalents"] +
                    tally["rating_points_lost"] + tally["lost_tie_points"] + review_cost * reviews)
            costs[f"breach{penalty}_review{review_cost}"] = round(cost/tally["cases"], 3)
    result["hypothetical_mean_loss"] = costs
    return result


def study(split):
    decks = json.loads((ROOT / f"{split}.json").read_text())
    keys = json.loads((ROOT / f"{split}-key.json").read_text())
    summaries = {}
    observations = defaultdict(list)
    subgroups = defaultdict(lambda: defaultdict(list))
    triples = defaultdict(lambda: defaultdict(list))
    trace = []
    extraction = []
    for deck in decks:
        family = deck["family"]
        for req, text in deck["requests"].items():
            intent = tuple(keys["intents"][family][req])
            mode = intent[0]
            parsed = read_intent({"catalogue":deck["catalogue"], "user":text})
            extraction.append({"family":family,"request":req,"reference":intent,"read":parsed})
            for layout, rows in deck["shortlists"].items():
                card = {"catalogue":deck["catalogue"], "user":text, "options":rows}
                label = keys["decisions"][layout][mode]
                worlds = reference_worlds(card, intent)
                winners = {winner for winner, _, _ in worlds}
                computed = next(iter(winners)) if len(winners) == 1 else "VERIFY"
                if computed != label:
                    raise ValueError(f"Reference disagreement at {family}/{req}/{layout}: {computed}, key {label}")
                row = {"family":family, "request":req, "layout":layout, "mode":mode, "answer":label}
                for channel, understanding in [("raw",parsed),("keyed",intent)]:
                    for name, method, weight in ARMS:
                        arm = channel + "/" + name
                        pred = decide(card, method, understanding, weight)
                        if decide({**card, "options":list(reversed(rows))}, method, understanding, weight) != pred:
                            raise ValueError(f"Display order changed {arm}")
                        result = measure(pred, label, worlds)
                        observations[arm].append(result)
                        for group in ["mode/" + mode, "family/" + family]:
                            subgroups[arm][group].append(result)
                        triples[arm][(family,layout)].append(pred == label)
                        row[arm] = pred
                trace.append(row)
    for arm, results in observations.items():
        summary = summarize(results)
        summary["all_three"] = sum(all(group) for group in triples[arm].values())
        summary["triplets"] = len(triples[arm])
        summary["by_group"] = {group:{k:v for k,v in summarize(records).items()
                                     if k in {"cases","exact","certain_breach","possible_only_breach","verify","ask_user"}}
                               for group, records in subgroups[arm].items()}
        summaries[arm] = summary
    paired = {}
    for baseline in ["raw/weighted_50","raw/weighted_101","raw/feasible_first"]:
        counts = Counter()
        for row in trace:
            candidate_ok = row["raw/bounds"] == row["answer"]
            baseline_ok = row[baseline] == row["answer"]
            counts["gain" if candidate_ok and not baseline_ok else "loss" if baseline_ok and not candidate_ok else "tie"] += 1
        paired[baseline] = {k:counts[k] for k in ["gain","loss","tie"]}
    return {"extraction":extraction, "summary":summaries, "paired_bounds":paired, "rows":trace}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--development-only", action="store_true")
    args = parser.parse_args()
    splits = ["development"] if args.development_only else ["development","challenge"]
    result = {split:study(split) for split in splits}
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
