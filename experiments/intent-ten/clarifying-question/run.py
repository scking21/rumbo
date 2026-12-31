"""Run from any directory with Python 3.10+. A questionless plan uses question = -1."""

import argparse
import csv
import itertools
import json
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from fixtures import PILOT, TEST

ROOT = Path(__file__).resolve().parent
SEED = 814273
DRAWS = 1000
WORLDS = range(8)
QUESTIONS = range(4)
ANSWERS = range(3)  # no, yes, unavailable
ACTIONS = range(3)
ENVIRONMENTS = ("ordinary", "changed-mix", "busy-responder")


def normalize(weights):
    return tuple(x / sum(weights) for x in weights)


def entropy(weights):
    return -sum(p * math.log2(p) for p in normalize(weights) if p > 0)


@dataclass
class Law:
    prior: tuple
    replies: dict  # (world, question) -> probabilities of no, yes, unavailable
    prices: dict  # (world, question) -> mean effort


@dataclass(frozen=True)
class Plan:
    q: int
    action: tuple  # next action for each possible answer


def response(yes, skip, wrong):
    p_yes = (1 - wrong) if yes else wrong
    return ((1 - skip) * (1 - p_yes), (1 - skip) * p_yes, skip)


def nominal(brief):
    prior = normalize(brief.estimated_counts)
    replies, prices = {}, {}
    for w, q in itertools.product(WORLDS, QUESTIONS):
        price = brief.questions[q][1]
        prices[w, q] = price
        replies[w, q] = response(brief.yes(w, q), .04 + .12 * price, .04 + .08 * price)
    return Law(prior, replies, prices)


def evaluation(brief, regime):
    priors = list(brief.heldout_counts)
    if regime == "changed-mix":
        # Exaggerate relative changes present in the independently specified counts.
        priors = [actual * actual / est for actual, est in zip(priors, brief.estimated_counts)]
    replies, prices = {}, {}
    for w, q in itertools.product(WORLDS, QUESTIONS):
        price = brief.questions[q][1]
        busy = regime == "busy-responder"
        skip = .04 + .19 * price + .035 * ((w + q) % 3) + (.29 if busy else 0)
        wrong = .03 + .085 * price + .02 * ((w + 2 * q) % 4) + (.11 if busy else 0)
        replies[w, q] = response(brief.yes(w, q), skip, wrong)
        prices[w, q] = price * (.9 + .12 * (w % 3)) * (2.7 if busy else 1.06)
    return Law(normalize(priors), replies, prices)


def best_action(joint, losses):
    return min(ACTIONS, key=lambda a: sum(p * row[a] for p, row in zip(joint, losses)))


def decoder(law, losses):
    direct = best_action(law.prior, losses)
    plans = {-1: Plan(-1, (direct,) * 3)}
    for q in QUESTIONS:
        actions = []
        for r in ANSWERS:
            joint = [law.prior[w] * law.replies[w, q][r] for w in WORLDS]
            actions.append(best_action(joint, losses))
        plans[q] = Plan(q, tuple(actions))
    return plans


def expected(law, losses, plan, price=True):
    if plan.q == -1:
        return sum(law.prior[w] * losses[w][plan.action[0]] for w in WORLDS)
    total = 0
    for w in WORLDS:
        action_risk = sum(law.replies[w, plan.q][r] * losses[w][plan.action[r]] for r in ANSWERS)
        total += law.prior[w] * (action_risk + (law.prices[w, plan.q] if price else 0))
    return total


def slot_entropy(brief, law, q):
    p = sum(law.prior[w] for w in WORLDS if brief.yes(w, q))
    return entropy((p, 1 - p))


def action_info(brief, law, q):
    joint = [[0.0 for _ in ACTIONS] for _ in ANSWERS]
    for w in WORLDS:
        ideal = brief.losses[w].index(0)
        for r in ANSWERS:
            joint[r][ideal] += law.prior[w] * law.replies[w, q][r]
    base = entropy([sum(row[a] for row in joint) for a in ACTIONS])
    return base - sum(sum(row) * entropy(row) for row in joint)


def selector_scores(brief, law, plans):
    losses = brief.losses
    severity = mean(x for row in losses for x in row if x)
    flat = [tuple(severity if x else 0 for x in row) for row in losses]
    flat_plans = decoder(law, flat)
    return {
        "slot entropy": {q: -slot_entropy(brief, law, q) for q in QUESTIONS},
        "action information": {q: -action_info(brief, law, q) for q in QUESTIONS},
        "action information per effort": {q: -action_info(brief, law, q) / brief.questions[q][1]
                                          for q in QUESTIONS},
        "net decision value": {q: expected(law, losses, plans[q]) for q in QUESTIONS},
        "flat error costs": {q: expected(law, flat, flat_plans[q]) for q in QUESTIONS},
        "ignore effort": {q: expected(law, losses, plans[q], price=False) for q in QUESTIONS},
    }


def choose(menu, scores):
    # Round near-equalities before using a stable question-index tie-break.
    return min(menu, key=lambda q: (round(scores[q], 12), q))


def draw(rng, probabilities):
    sample = rng.random()
    pos = 0.0
    for i, p in enumerate(probabilities):
        pos += p
        if sample < pos:
            return i
    return len(probabilities) - 1


def sample_outcomes(law, seed, n):
    rng = random.Random(seed)
    cases = []
    for _ in range(n):
        w = draw(rng, law.prior)
        replies = tuple(draw(rng, law.replies[w, q]) for q in QUESTIONS)
        effort = tuple(law.prices[w, q] * rng.uniform(.75, 1.25) for q in QUESTIONS)
        cases.append((w, replies, effort))
    return cases


def realized(brief, plan, no_question, cases):
    action_loss = wrong = effort = same = unavailable = 0
    for world, replies, prices in cases:
        asked = plan.q >= 0
        reply = replies[plan.q] if asked else 0
        action = plan.action[reply]
        cost = brief.losses[world][action]
        wrong += cost > 0
        action_loss += cost
        if asked:
            effort += prices[plan.q]
            same += action == no_question.action[0]
            unavailable += reply == 2
    n = len(cases)
    return {
        "wrong": wrong / n, "action_loss": action_loss / n, "effort": effort / n,
        "total": (action_loss + effort) / n, "same_action_after_ask": same / n,
        "unavailable": unavailable / n,
    }


def rows_for(brief, index, n):
    model = nominal(brief)
    plans = decoder(model, brief.losses)
    scores = selector_scores(brief, model, plans)
    model_risk = {q: expected(model, brief.losses, plan) for q, plan in plans.items()}
    for ri, regime in enumerate(ENVIRONMENTS):
        actual = evaluation(brief, regime)
        privileged = decoder(actual, brief.losses)
        actual_risk = {q: expected(actual, brief.losses, plan) for q, plan in privileged.items()}
        for q in QUESTIONS:
            # Exhaust all 27 reply-to-action rules to verify the reference decoder.
            brute = min(expected(actual, brief.losses, Plan(q, mapping))
                        for mapping in itertools.product(ACTIONS, repeat=len(ANSWERS)))
            assert math.isclose(brute, actual_risk[q])
        actual_fixed_decoder = {q: expected(actual, brief.losses, plan) for q, plan in plans.items()}
        cases = sample_outcomes(actual, SEED + 100 * index + ri, n)
        # Plans are reused across menus, scored on the same potential responses.
        observed = {}
        for dec in (plans, privileged):
            for plan in dec.values():
                key = (plan, dec[-1])
                if key not in observed:
                    observed[key] = realized(brief, plan, dec[-1], cases)
        for omitted in (-1, *QUESTIONS):
            menu = [q for q in QUESTIONS if q != omitted]
            candidate = {name: choose(menu, rank) for name, rank in scores.items()}
            candidate.update({"first unknown": menu[0], "reverse first": menu[-1]})
            all_informative = all(len(set(plans[q].action)) > 1 for q in menu)
            for mode in ("forced", "optional"):
                allowed = menu if mode == "forced" else [-1, *menu]
                oracle = choose(allowed, actual_risk)
                best_fixed = choose(allowed, actual_fixed_decoder)
                oracle_obs = observed[privileged[oracle], privileged[-1]]
                selected = {**candidate, "privileged reference": oracle}
                if mode == "optional":
                    selected["direct"] = -1
                for name, q in selected.items():
                    dec = privileged if name == "privileged reference" else plans
                    if mode == "optional" and dec is plans and model_risk[q] >= model_risk[-1] - 1e-12:
                        q = -1
                    plan = dec[q]
                    out = observed[plan, dec[-1]]
                    expected_total = expected(actual, brief.losses, plan)
                    useless = q != -1 and expected_total >= expected(actual, brief.losses, dec[-1]) - 1e-12
                    best_with_decoder = oracle if dec is privileged else best_fixed
                    best_risk = (actual_risk if dec is privileged else actual_fixed_decoder)[best_with_decoder]
                    yield {
                        "brief": brief.name, "regime": regime, "omitted": omitted,
                        "menu_changes_action": all_informative, "mode": mode, "method": name,
                        "question": q, "decoder_no_yes_missing": ' '.join(str(a) for a in plan.action),
                        "asked": int(q >= 0), "no_net_value_ask": int(useless), **out,
                        "excess_to_reference": out["total"] - oracle_obs["total"],
                        "expected_total": expected_total,
                        "expected_reference_gap": expected_total - actual_risk[oracle],
                        "best_with_same_decoder": best_with_decoder,
                        "selection_regret": expected_total - best_risk,
                        "best_question_or_tied": int(expected_total <= best_risk + 1e-12),
                    }


METRICS = (
    "total", "action_loss", "effort", "wrong", "asked", "no_net_value_ask", "same_action_after_ask",
    "unavailable", "excess_to_reference", "expected_total", "expected_reference_gap", "selection_regret", "best_question_or_tied",
)


def aggregate(rows, keys):
    bins = defaultdict(list)
    for row in rows:
        bins[tuple(row[k] for k in keys)].append(row)
    return [{**dict(zip(keys, group)), "cells": len(group_rows),
             **{m: round(mean(row[m] for row in group_rows), 6) for m in METRICS}}
            for group, group_rows in sorted(bins.items())]


def check(brief):
    assert all(len(row) == len(ACTIONS) and row.count(0) == 1 and min(row) == 0 for row in brief.losses)
    for law in (nominal(brief), *(evaluation(brief, r) for r in ENVIRONMENTS)):
        assert len(law.prior) == 8 and math.isclose(sum(law.prior), 1)
        for probs in law.replies.values():
            assert min(probs) > 0 and math.isclose(sum(probs), 1)
        for q in QUESTIONS:
            assert 0 < sum(brief.yes(w, q) for w in WORLDS) < 8


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true", help="exercise one excluded pilot only")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    briefs = (PILOT,) if args.pilot else TEST
    assert {q[0] for b in TEST for q in b.questions}.isdisjoint(q[0] for q in PILOT.questions)
    assert {a for b in TEST for a in b.actions}.isdisjoint(PILOT.actions)
    rows = []
    for i, b in enumerate(briefs):
        check(b)
        rows.extend(rows_for(b, i + (0 if args.pilot else 1), DRAWS))
    assert len(rows) == len(briefs) * len(ENVIRONMENTS) * 5 * (9 + 10)
    assert min(r["selection_regret"] for r in rows) >= -1e-10
    assert all(r["selection_regret"] <= r["expected_reference_gap"] + 1e-10 for r in rows)
    assert all(abs(r["total"] - r["expected_total"]) < .6 for r in rows)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "cells.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in r.items()})
    split = ["mode", "method"]
    summary = {
        "seed": SEED, "draws_per_brief_regime": DRAWS, "briefs": [b.name for b in briefs],
        "distinct_world_draws": len(briefs) * len(ENVIRONMENTS) * DRAWS,
        "by_mode": aggregate(rows, split), "by_regime": aggregate(rows, ["regime", *split]),
        "by_brief": aggregate(rows, ["brief", *split]),
        "all_questions_change_an_action": aggregate([r for r in rows if r["menu_changes_action"]], split),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    for row in summary["by_mode"]:
        print(f"{row['mode']:8} {row['method']:22} total {row['total']:.3f} "
              f"wrong {row['wrong']:.1%} ask {row['asked']:.1%} needless {row['no_net_value_ask']:.1%}")


if __name__ == "__main__":
    main()
