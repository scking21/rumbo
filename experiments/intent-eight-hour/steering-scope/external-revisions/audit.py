"""Check audit cases against the separate compact 2.0 program, and replay scores."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import re

from frame import FIELDS, archive

def parse_compact(text):
    # Only list and literal boundaries are needed. Type applications stay in their own list.
    stack, root = [], []
    current = root
    for token in re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+', text):
        if token == "(":
            child = []
            current.append(child)
            stack.append(current)
            current = child
        elif token == ")":
            current = stack.pop()
        else:
            current.append(token)
    if stack or len(root) != 1:
        raise ValueError("invalid compact tree")
    return root[0]

def compact_target(text):
    expr = parse_compact(text)
    env = {}
    def deref(value):
        while isinstance(value, str) and value in env:
            value = env[value]
        return value
    while expr[0] == "let":
        bindings = expr[1]
        env.update(zip(bindings[::2],bindings[1::2]))
        expr = deref(expr[2])
    assert expr[0] == "Yield"
    body = deref(expr[1])
    if body[0] == "Execute":
        revision = deref(body[1])
        assert revision[0] == "ReviseConstraint" and len(revision) == 4
        new = deref(revision[3])
    else:
        assert body[0] == "UpdateCommitEventWrapper"
        update = deref(body[1])
        assert update[0] == "UpdatePreflightEventWrapper" and len(update) == 3
        new = deref(update[2])
    def target_fields(node):
        node = deref(node)
        if node[0] == "&":
            return set().union(*(target_fields(part) for part in node[1:]))
        m = re.fullmatch(r"Event\.(\w+)_\?",node[0])
        if not m or m[1] not in FIELDS:
            raise ValueError("unsupported compact target encoding")
        return {m[1]}
    return sorted(target_fields(new))

def run(cache, results):
    summary = json.loads((results/"validation-summary.json").read_text())
    ids = json.loads((results/"audit-ids.json").read_text())
    raw = (results/"validation-predictions.jsonl").read_bytes()
    assert sha256(raw).hexdigest() == summary["predictions_sha256"]
    records = {}
    exact = Counter()
    for line in raw.splitlines():
        item = json.loads(line)
        key = (item["dialogue"],item["index"])
        assert key not in records
        records[key] = item
        for m, pred in item["predictions"].items():
            equal = set(pred) == set(item["target"])
            if item["role"] in ("direct_update","revise_update"):
                exact[m] += equal
    for m,n in summary["strata"]["update_primary"]["methods"].items():
        assert exact[m] == n["exact"]
    groups = {tuple(key) for values in ids.values() for key in values}
    cases = []
    path, name, _ = archive(cache,"valid")
    with ZipFile(path) as z, z.open(name) as f:
        for line in f:
            d = json.loads(line)
            for turn in d["turns"]:
                key = (d["dialogue_id"], turn["turn_index"])
                if key not in groups:
                    continue
                item = records[key]
                try:
                    other = compact_target(turn["lispress"])
                    status = "matches" if other == item["target"] else "different"
                except (IndexError, AssertionError, TypeError, ValueError):
                    other, status = None, "unsupported"
                cases.append({"dialogue": key[0],"index": key[1],"compact": other,
                              "named": item["target"],"status": status})
    assert len(cases) == len(groups)
    (results/"compact-audit.json").write_text(json.dumps(cases,sort_keys=True,indent=2)+"\n")
    print(json.dumps({"compact":Counter(x["status"] for x in cases),
                      "primary_exact_counts_reproduced":dict(exact)}, sort_keys=True))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    run(a.cache, a.out)
