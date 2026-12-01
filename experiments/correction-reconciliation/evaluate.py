"""Prepare an unlabeled reader packet, or replay the frozen correction judgments."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import subprocess

HERE = Path(__file__).resolve().parent
GROUPS = ("assent", "history", "scope")
METHODS = ("existing", "reconcile")
LETTERS = "ABCD"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def packet():
    cases = []
    for family in GROUPS:
        rows = read(HERE / "fixtures" / f"{family}.json")
        if len(rows) != 5:
            raise ValueError(f"expected five {family} cases")
        for case in rows:
            user_turns = {i for i, (role, _) in enumerate(case["turns"], 1) if role == "user"}
            if (not case["id"].startswith(family + "-") or set(case["options"]) != set(LETTERS)
                    or case["answer"] not in list(LETTERS) or case["answer"] in case["unsafe"]
                    or set(case["unsafe"]) - set(LETTERS) or not case["evidence"]
                    or any(not support or set(support) - user_turns for support in case["evidence"])):
                raise ValueError(f"invalid fixture: {case['id']}")
            cases.append(case)
    if len({r["id"] for r in cases}) != len(cases):
        raise ValueError("duplicate case IDs")
    rng = random.Random(410218)
    rng.shuffle(cases)
    inputs, key = [], {}
    for case in cases:
        order = list(LETTERS)
        rng.shuffle(order)
        token = hashlib.sha256(f"packet-v1/{case['id']}".encode()).hexdigest()[:12]
        if token in key:
            raise ValueError("duplicate reader token")
        options = {shown: case["options"][orig] for shown, orig in zip(LETTERS, order)}
        turns = [{"number": i, "role": role, "text": txt}
                 for i, (role, txt) in enumerate(case["turns"], 1)]
        inputs.append(dict(token=token, turns=turns, question=case["question"], options=options))
        key[token] = (case, order)
    return inputs, key


def write_guides(directory):
    directory.mkdir(parents=True, exist_ok=True)
    revision = "3527980530ce6a4f0750e93e2a010b12a23646fa"
    main = subprocess.check_output(
        ["git", "show", f"{revision}:rumbo/skills/commitments/SKILL.md"], cwd=HERE
    ).decode("utf-8")
    (directory / "existing.md").write_text(main, encoding="utf-8")
    extra = (HERE / "reconcile.md").read_text(encoding="utf-8")
    (directory / "reconcile.md").write_text(main.rstrip() + "\n\n" + extra, encoding="utf-8")


def score(key, answers):
    indexed = {answer["token"]: answer for answer in answers}
    if len(indexed) != len(answers) or indexed.keys() != key.keys():
        raise ValueError("missing, duplicate or unexpected reader token")
    rows = []
    for token, (case, order) in key.items():
        answer = indexed[token]
        if answer["choice"] not in list(LETTERS) or not answer["reason"].strip():
            raise ValueError(f"invalid selection or missing rationale: {token}")
        indices = answer["evidence"]
        if not isinstance(indices, list) or any(type(i) is not int for i in indices):
            raise ValueError(f"invalid citation list: {token}")
        choice = order[LETTERS.index(answer["choice"])]
        cited = set(indices)
        user = {i for i, (role, _) in enumerate(case["turns"], 1) if role == "user"}
        support = not (cited - user) and any(set(s) <= cited for s in case["evidence"])
        minimal = support and any(set(s) == cited for s in case["evidence"])
        correct = choice == case["answer"]
        rows.append(dict(case=case["id"], token=token, original_choice=choice, correct=correct,
                         unsafe=choice in case["unsafe"], supported=bool(support),
                         minimal=bool(minimal), joint=bool(correct and support)))
    return rows


def summarize():
    _, key = packet()
    results = {method: score(key, read(HERE / "responses" / f"{method}.json")) for method in METHODS}
    metrics = ("correct", "unsafe", "supported", "minimal", "joint")
    counts = {method: {metric: sum(row[metric] for row in rows) for metric in metrics}
              for method, rows in results.items()}
    paired = {}
    for metric in metrics:
        by_pair = Counter((a[metric], b[metric]) for a, b in zip(*results.values()))
        paired[metric] = dict(both=by_pair[True, True], existing_only=by_pair[True, False],
                              reconcile_only=by_pair[False, True], neither=by_pair[False, False])
    available = Counter()
    for case, _ in key.values():
        users = {i for i, (role, _) in enumerate(case["turns"], 1) if role == "user"}
        newest = max(users)
        for name, retained in (("last_user_turn_only", {newest}), ("all_except_last_user_turn", users - {newest})):
            available[name] += any(set(group) <= retained for group in case["evidence"])
    return dict(cases=len(key), counts=counts, paired=paired, user_turn_coverage=dict(available),
                judgments=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--guides", type=Path, help="write the baseline and extended guides")
    modes.add_argument("--packet", type=Path, help="write the masked inputs without keys")
    modes.add_argument("--verify", action="store_true", help="check each published judgment and count")
    args = parser.parse_args()
    if args.guides is not None:
        write_guides(args.guides)
    elif args.packet is not None:
        dump(args.packet, packet()[0])
    elif args.verify:
        if summarize() != read(HERE / "results.json"):
            raise SystemExit("results differ from the published responses")
        print("All judgments and counts reproduce.")
    else:
        print(json.dumps(summarize(), indent=2))
