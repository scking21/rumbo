"""Build masked reader packets using public inputs only. Python 3.11+, stdlib."""
import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

SEED = 649372081
POLICIES = ("ordinary", "evidence")
ORIGINS = ("a", "b")


def rng(label):
    return random.Random(f"{SEED}|{label}")


def write_new(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(contents)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("author_a_public", type=Path)
    parser.add_argument("author_b_public", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prompts = json.loads(Path(__file__).with_name("prompts.json").read_text())
    panels = defaultdict(list)
    rows_by_id = {}
    inputs = {}
    for origin, path in zip(ORIGINS, (args.author_a_public, args.author_b_public)):
        raw = path.read_bytes()
        inputs[origin] = hashlib.sha256(raw).hexdigest()
        groups = defaultdict(list)
        for line in raw.splitlines():
            row = json.loads(line)
            assert len(row["actions"]) == 2 and all(isinstance(action, str) for action in row["actions"])
            assert row["transcript"] and all(set(("role", "text")) <= set(t) for t in row["transcript"])
            source_id = (origin, str(row["id"]))
            assert source_id not in rows_by_id
            rows_by_id[source_id] = row
            groups[str(row["group"])].append(str(row["id"]))
        assert len(groups) == 8 and all(len(pair) == 2 for pair in groups.values())
        names = sorted(groups)
        rng(f"{origin}:groups").shuffle(names)
        for panel in range(2):
            panel_groups = names[4*panel:4*panel+4]
            variant_orders = [0, 0, 1, 1]
            rng(f"{origin}:{panel}:variants").shuffle(variant_orders)
            for side in range(2):
                swaps = [False, False, True, True]
                rng(f"{origin}:{panel}:{side}:options").shuffle(swaps)
                for i, name in enumerate(panel_groups):
                    pair = sorted(groups[name])
                    rank = variant_orders[i] ^ side
                    panels[panel, side, origin].append((name, pair[rank], swaps[i], rank))
    desk_codes = [f"desk-{i:02d}" for i in range(1, 9)]
    rng("desks").shuffle(desk_codes)
    case_codes = [f"T{i:03d}" for i in range(101, 133)]
    rng("cases").shuffle(case_codes)
    case_id = dict(zip(sorted(rows_by_id), case_codes))
    registry = []
    instructions = {}
    for panel in range(2):
        for side in range(2):
            schedule = []
            local = {origin: panels[panel, side, origin][:] for origin in ORIGINS}
            for origin in ORIGINS:
                rng(f"{panel}:{side}:{origin}:serial").shuffle(local[origin])
            for half in range(2):
                origins = ["a", "a", "b", "b"]
                rng(f"{panel}:{side}:{half}:serial").shuffle(origins)
                for origin in origins:
                    group, source, swap, rank = local[origin].pop()
                    row = rows_by_id[origin, source]
                    actions = row["actions"][::-1] if swap else row["actions"]
                    transcript = [{"turn": n, "role": t["role"], "text": t["text"]} for n, t in enumerate(row["transcript"], 1)]
                    masked = {"id": case_id[origin, source], "conversation": transcript, "A": actions[0], "B": actions[1]}
                    entry = {"origin": origin, "group": group, "source": source, "id": masked["id"], "swap": swap, "rank": rank, "position": len(schedule)+1}
                    schedule.append((masked, entry))
            for policy in POLICIES:
                desk = desk_codes.pop()
                packet = {"task": prompts[policy], "response_format": prompts["response_contract"], "cases": [m for m, e in schedule]}
                write_new(args.output/"packets"/f"{desk}.json", json.dumps(packet, ensure_ascii=False, indent=2)+"\n")
                instructions[desk] = {"policy": policy, "panel": panel, "side": side}
                for masked, entry in schedule:
                    registry.append({"desk": desk, "policy": policy, **entry})
    write_new(args.output/"assignment.jsonl", "".join(json.dumps(row)+"\n" for row in registry))
    write_new(args.output/"desks.json", json.dumps(instructions, indent=2)+"\n")
    write_new(args.output/"public-input-hashes.json", json.dumps(inputs, indent=2)+"\n")

if __name__ == "__main__":
    main()
