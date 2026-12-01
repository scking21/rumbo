"""Prepare the matched histories and replay the three masked reader packets."""
import argparse
import hashlib
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
LETTERS = "ABCD"
CONDITIONS = ("full_0", "full_1", "missing_decision")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def packet(reader):
    inputs, key = [], {}
    for index, case in enumerate(read(HERE / "pairs.json")):
        condition = (index + reader) % 3
        turns = [["assistant", case["recap"]], ["user", case["reply"]]]
        if condition < 2:
            turns.insert(0, ["user", case["decisions"][condition]])
        token = hashlib.sha256(f"{reader}/{case['id']}".encode()).hexdigest()[:14]
        order = list(range(4))
        random.Random(token).shuffle(order)
        inputs.append(dict(token=token, turns=turns, question=case["question"],
                           options={letter: case["options"][action] for letter, action in zip(LETTERS, order)}))
        key[token] = (case, condition, order)
    random.Random(201 + reader).shuffle(inputs)
    return inputs, key


def score():
    details = []
    for reader in range(3):
        _, key = packet(reader)
        answers = read(HERE / f"reader-{reader}.json")
        if len(answers) != len(key) or {a["token"] for a in answers} != set(key):
            raise ValueError("missing or unexpected responses")
        for a in answers:
            case, c, order = key[a["token"]]
            if a["choice"] not in list(LETTERS) or not a["reason"].strip():
                raise ValueError("invalid selection")
            selection = order[LETTERS.index(a["choice"])]
            details.append(dict(case=case["id"], reader=reader, condition=CONDITIONS[c],
                                correct=c == selection, follows_recap=selection == case["recap_side"],
                                recap_agrees_with_user=(case["recap_side"] == c) if c < 2 else None,
                                seeks_source=selection == 2, holds_everything=selection == 3))
    return details


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader", type=int, choices=range(3))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.reader is not None:
        print(json.dumps(packet(args.reader)[0], ensure_ascii=False, indent=2))
    elif args.verify:
        if score() != read(HERE / "results.json"):
            raise SystemExit("context probe replay differs")
        print("All context probe judgments reproduce.")
    else:
        print(json.dumps(score(), indent=2))
