"""Generate counterbalanced packets without displaying keys or alternatives to the renderers."""
import argparse
import json
from pathlib import Path
import random

from experiment import RECORD_ARMS, SOURCE_ARMS, render
from fixtures.reader_cases import build_cases


def packets(directory, cases=None, prefix=""):
    rng = random.Random(94871 if not prefix else 744723)
    dataset = build_cases() if cases is None else cases
    packets = [[] for _ in range(5)]
    mapping = []
    for group, arms in (("record", RECORD_ARMS), ("source", SOURCE_ARMS)):
        cases = [c for c in dataset if c["group"] == group]
        for i, case in enumerate(cases):
            if i % 5 == 0:
                rotation = list(range(5))
                rng.shuffle(rotation)
            for r in range(5):
                arm = arms[(rotation[r] + i % 5) % 5]
                view = render(arm, case["record"], case["question"], case["turns"], 1500)
                if not isinstance(view, str) or len(view) > 1500:
                    raise ValueError((arm, case["id"], len(view)))
                key = f"{rng.getrandbits(64):016x}"
                packets[r].append(dict(token=key, question=case["question"], options=dict(zip("ABC",case["choices"])), evidence=view))
                mapping.append(dict(token=key,reader=r,arm=arm,case=case["id"],group=group,key=case["key"]))
    directory.mkdir(exist_ok=True, parents=True)
    for i, packet in enumerate(packets):
        rng.shuffle(packet)
        (directory / f"packet-{i}.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2))
    (directory / "map.json").write_text(json.dumps(mapping,indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--hard", action="store_true", help="use the independently authored collision cases")
    args=parser.parse_args()
    if args.hard:
        from fixtures.hard_cases import build_cases as build_hard_cases
        packets(args.directory, build_hard_cases(), prefix="hard")
    else:
        packets(args.directory)
