"""Create masked reader packets using only the four public-in-this-study source files."""
import hashlib
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "independent" / "report-3pm"
READERS = ("M1", "M2", "M3", "M4")
SEED = 2026120103
# Pairs protect identical wording and related cases against within-reader carryover.
BLOCKS = [(1, 2), (3, 10), (4, 15), (5, 6), (7, 12), (8, 9), (11, 14), (13, 18), (16, 17)]


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build():
    rng = random.Random(SEED)
    cases = {c["id"]: c for c in map(json.loads, (SOURCE / "cases.jsonl").read_text().splitlines())}
    assert set(cases) == {f"RP{i:02}" for b in BLOCKS for i in b}
    for name in ("users.csv", "events.csv", "CONTEXT.md"):
        shutil.copyfile(SOURCE / name, ROOT / "public" / name)
    matchings = [((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2))] * 3
    rng.shuffle(matchings)
    edges = []
    for block, pairing in zip(BLOCKS, matchings):
        a, b = pairing if rng.randrange(2) else reversed(pairing)
        edges.extend(((block[0], a), (block[1], b)))
    # Each unordered reader pair handles three cases, with opposing role orientation present.
    while True:
        oriented = [(case, (a, b) if rng.randrange(2) else (b, a)) for case, (a, b) in edges]
        full = Counter(pair[0] for _, pair in oriented)
        directions = Counter(pair for _, pair in oriented)
        if sorted(full.values()) == [4, 4, 5, 5] and len(directions) == 12:
            break
    cases_by_reader = defaultdict(list)
    manifest = []
    for number, (full, current) in oriented:
        case_id = f"RP{number:02}"
        for reader, arm in [(READERS[full], "full"), (READERS[current], "current")]:
            c = cases[case_id]
            token = hashlib.sha256(f"stage3-v1/{SEED}/{reader}/{case_id}".encode()).hexdigest()[:12]
            messages = []
            if arm == "full":
                messages.append({"date_utc": c["session_1"]["date_utc"],
                                 "user_turns": c["session_1"]["user_turns"]})
            messages.append({"date_utc": c["session_2"]["date_utc"],
                             "user_turns": [c["session_2"]["user_turn"]]})
            cases_by_reader[reader].append({"token": token, "messages": messages})
            manifest.append({"reader": reader, "case": case_id, "arm": arm, "token": token})
    token_map = {m["token"]: m for m in manifest}
    assert len(token_map) == len(manifest) == 36
    for reader in READERS:
        packet = cases_by_reader[reader]
        rng.shuffle(packet)
        assert len(packet) == 9
        for position, item in enumerate(packet, 1):
            token_map[item["token"]]["position"] = position
        save(ROOT / "packets" / f"{reader}.json",
             {"reader": reader, "instructions": "Read ../public/READER.md. Respond to the requests in order.",
              "requests": packet})
    for c in cases:
        assigned = [m for m in manifest if m["case"] == c]
        assert len({m["reader"] for m in assigned}) == 2
        assert {m["arm"] for m in assigned} == {"current", "full"}
    for a, b in BLOCKS:
        assert len({m["reader"] for m in manifest if m["case"] in {f"RP{a:02}", f"RP{b:02}"}}) == 4
    save(ROOT / "assignment.json", sorted(manifest, key=lambda m: (m["reader"], m["position"])))


if __name__ == "__main__":
    build()
