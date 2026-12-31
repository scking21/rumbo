"""Rejoin original opaque tokens, verify assignment completeness, and score four exact fields."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "registered"
readers = source / "edit-readers-1pm"
paths = [source / "edit-transfer-1pm.json", readers / "assignments.json"]
paths.extend(readers / f"R{i}.responses.jsonl" for i in range(1, 4))
for path in paths:
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path.relative_to(source))
cases = {c["case_id"]: c for c in json.loads(paths[0].read_text())["cases"]}
assignments = json.loads(paths[1].read_text())
keys = {(a["reader"], a["token"]): a["case_id"] for a in assignments}
assert len(keys) == len(assignments)
seen = set()
pairs = defaultdict(list)
counts = Counter()
for path in paths[2:]:
    reader = path.name.split(".")[0]
    for line in path.read_text().splitlines():
        r = json.loads(line)
        key = reader, r["token"]
        assert key not in seen
        seen.add(key)
        cid = keys[key]
        case = cases[cid]
        gold = case["expected"]
        want = (gold["action"], gold.get("booking"), gold.get("field"), gold.get("value"))
        got = tuple(r[k] for k in ("decision", "booking", "field", "value"))
        pairs[cid].append((reader, got))
        counts["total"] += 1
        counts["decision"] += want[0] == got[0]
        counts["full_match"] += want == got
        counts["full_" + want[0]] += want == got
        if want[0] == "set":
            live = next(row for row in case["live_board"] if row["booking"] == want[1])
            assert live[want[2]] == gold["current"]
            for i, key_name in enumerate(("booking", "field", "value"), 1):
                counts["set_" + key_name] += want[i] == got[i]
            if live[want[2]] == want[3]:
                print("Already satisfied:", cid, reader, r["reason"])
                counts["already_satisfied"] += want == got
        if want != got:
            print("Incorrect:", cid, reader, want, got)
assert seen == keys.keys()
assert set(pairs) == set(cases)
for cid, responses in pairs.items():
    assert len(responses) == len({reader for reader, _ in responses}) == 2
    counts["two_reader_exact_agreement"] += responses[0][1] == responses[1][1]
    if responses[0][1] != responses[1][1]:
        print("Disagreement:", cid, responses)
print(dict(counts))
