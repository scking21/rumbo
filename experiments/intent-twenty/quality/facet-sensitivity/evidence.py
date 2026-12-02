"""Replay or verify the frozen nested-facet experiment."""
import argparse
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

from scipy.special import betaincinv

ROOT = Path(__file__).resolve().parent
UPSTREAM = Path("experiments/intent-twenty/lanes/19_facets/experiment.py")
EXPECTED_SOURCE = "585fc6f5158da2e0eb01d6426c3f0ab1a6ceafb222b09342cca823cb048f8685"
EXPECTED_PLAN = "fe50b7eb37f6e8d376ae163f256530112678b8723308a64f2fbc9f20d018a900"
IMPLICIT = re.compile(r"(Find|Show me|Shortlist|Return) (itineraries|hotels|courses) with [^.!?]+[.]")
RULES = ("original", "listing-wide", "set-valued")
N = 1350


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def load_source(path):
    assert digest(path.read_bytes()) == EXPECTED_SOURCE
    spec = importlib.util.spec_from_file_location("upstream_facets", path)
    lane = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lane)
    return lane


def seed_for(index):
    key = f"rumbo84/facet-sensitivity/v1/{index}".encode()
    return 2**256 + int.from_bytes(hashlib.sha256(key).digest(), "big")


def evaluate(lane, index):
    seed = seed_for(index)
    case, family, wanted, scope = lane.generate(seed)
    child_field = lane.DOMAINS[case["domain"]][2]
    same_ids, wide_ids = [], []
    needs = set(wanted)
    for record in case["records"]:
        children = [set(child["features"]) for child in record[child_field]]
        if any(needs <= child for child in children):
            same_ids.append(record["id"])
        if needs <= set().union(*children):
            wide_ids.append(record["id"])
    same = {"action": "return", "ids": sorted(same_ids)}
    wide = {"action": "return", "ids": sorted(wide_ids)}
    ask = {"action": "clarify", "field": "facet_scope"}
    original = lane.oracle(case["records"], child_field, wanted, scope)
    assert original == {"ask": ask, "same": same, "any": wide}[scope]

    implicit = IMPLICIT.fullmatch(case["request"]) is not None
    alternative = wide if implicit else original
    admissible = [original]
    if implicit and same != wide:
        assert original == same
        admissible.extend((wide, ask))
    policies = [lane.baseline(case), lane.candidate(case)]
    targets = ([original], [alternative], admissible)
    scores = [[int(prediction in target) for prediction in policies] for target in targets]
    return dict(index=index, seed=str(seed), case=case, family=family, wanted=wanted,
                scope=scope, split="implicit" if implicit else "explicit",
                original=original, alternative=alternative, admissible=admissible,
                predictions=policies, scores=scores)


def exact_binomial_interval(k, n, alpha):
    if not n:
        return None
    lo = 0.0 if k == 0 else float(betaincinv(k, n-k+1, alpha/2))
    hi = 1.0 if k == n else float(betaincinv(k+1, n-k, 1-alpha/2))
    return [lo, hi]


def paired_interval(gains, losses, n, alpha=.05):
    g_lo, g_hi = exact_binomial_interval(gains, n, alpha/2)
    l_lo, l_hi = exact_binomial_interval(losses, n, alpha/2)
    return [g_lo - l_hi, g_hi - l_lo]


def sign_test(plus, minus):
    n = plus + minus
    if n == 0:
        return 1.
    tail = sum(math.comb(n, k) for k in range(min(plus, minus)+1))
    return min(1., 2 * tail / (1 << n))


def summarize(rows):
    gets = {name: [] for name in ("overall", "explicit", "implicit")}
    for row in rows:
        gets["overall"].append(row)
        gets[row["split"]].append(row)
        gets.setdefault("family/" + row["family"], []).append(row)
    table, macro = {}, {}
    family_keys = sorted(group for group in gets if group.startswith("family/"))
    assert len(family_keys) == 9
    for rule_id, rule in enumerate(RULES):
        table[rule] = {}
        for group, sample in gets.items():
            pairs = [tuple(row["scores"][rule_id]) for row in sample]
            n = len(pairs)
            both, neither = pairs.count((1, 1)), pairs.count((0, 0))
            gain, loss = pairs.count((0, 1)), pairs.count((1, 0))
            table[rule][group] = dict(n=n, both=both, neither=neither, gains=gain,
                losses=loss, baseline=both+loss, candidate=both+gain, delta=(gain-loss)/n,
                ci95=paired_interval(gain, loss, n), sign_p=sign_test(gain, loss))
        families = [table[rule][key] for key in family_keys]
        bounds = [paired_interval(s["gains"], s["losses"], s["n"], .05 / len(families))
                  for s in families]
        positive = sum(s["delta"] > 0 for s in families)
        negative = sum(s["delta"] < 0 for s in families)
        macro[rule] = dict(delta=sum(s["delta"] for s in families)/len(families),
            ci95=[sum(b[i] for b in bounds)/len(bounds) for i in (0,1)],
            positive=positive, negative=negative, tied=len(families)-positive-negative,
            sign_p=sign_test(positive, negative),
            discordant_family_positive_share_ci95=exact_binomial_interval(
                positive, positive+negative, .05))
    return dict(rules=list(RULES), method_order=["baseline", "candidate"],
                n=len(rows), unique_seeds=len({r["seed"] for r in rows}),
                implicit_material=sum(r["split"] == "implicit" and r["original"] != r["alternative"] for r in rows),
                tables=table, macro=macro)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "verify"))
    parser.add_argument("--lane", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    source = args.lane or next(path for path in (Path.cwd()/UPSTREAM, Path("/workspace/rumbo-twenty")/UPSTREAM)
                               if path.is_file())
    assert digest((ROOT/"protocol.md").read_bytes()) == EXPECTED_PLAN
    lane = load_source(source)
    rows = [evaluate(lane, i) for i in range(N)]
    total = summarize(rows)
    assert total["unique_seeds"] == N
    raw = b"".join(encoded(row) for row in rows)
    summary = json.dumps(total, indent=2, sort_keys=True).encode() + b"\n"
    raw_path, totals_path = args.out/"rows.jsonl.gz", args.out/"results.json"
    if args.mode == "run":
        args.out.mkdir(parents=True, exist_ok=True)
        with raw_path.open("xb") as target:
            target.write(gzip.compress(raw, compresslevel=3, mtime=0))
        with totals_path.open("xb") as target:
            target.write(summary)
    else:
        assert gzip.decompress(raw_path.read_bytes()) == raw, "replayed rows differ"
        assert totals_path.read_bytes() == summary, "replayed table differs"
    print(json.dumps(dict(mode=args.mode, n=len(rows), raw_sha256=digest(raw),
        gz_sha256=digest(raw_path.read_bytes()), results_sha256=digest(summary),
        source_sha256=EXPECTED_SOURCE, protocol_sha256=EXPECTED_PLAN)))


if __name__ == "__main__":
    main()
