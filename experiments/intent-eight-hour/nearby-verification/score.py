"""Replay the registered selective reader from original sources and portable span receipts."""

import argparse
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import numpy as np
from tokenizers import Tokenizer

import panel
import policy


HERE = Path(__file__).resolve().parent
METHODS = ("default", "calibrated", "candidate", "always_withhold")
STATUSES = ("exact", "partial", "zero", "withheld")
METRICS = ("exact", "wrong", "zero_f1", "withheld", "unconditional_f1")
BOOTSTRAP_DRAWS = 5000
BOOTSTRAP_SEED = 20261202


def require(condition, message):
    if not condition:
        raise ValueError(message)


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def load_receipts(evidence):
    freeze = json.loads((evidence / "freeze.json").read_bytes())
    raw = (evidence / "panel.jsonl").read_bytes()
    require(panel.sha(raw) == freeze["manifest_sha256"], "Frozen manifest integrity")
    require(panel.sha((HERE / "panel.py").read_bytes()) == freeze["panel_code_sha256"], "Frozen panel code integrity")
    rows = [json.loads(line) for line in raw.splitlines()]
    required = {}
    for row in rows:
        for population in row["populations"].values():
            if population["status"] == "eligible":
                for d in population["arms"].values():
                    for entry in (d["a"], d["b"], *d["local"]):
                        key, length = entry["input"], entry["tokens"]
                        require(required.get(key, length) == length, "Conflicting input length")
                        required[key] = length

    raw_predictions = (evidence / "predictions.jsonl").read_bytes()
    receipts = {}
    for line in raw_predictions.splitlines():
        p = json.loads(line)
        key = p["input"]
        require(key not in receipts and key in required and p["tokens"] == required[key], "Receipt identity")
        require(len(p["chars"]) == 2 and all(type(i) is int for i in p["chars"]) and math.isfinite(p["margin"]),
                "Receipt numerical fields")
        # The verifier can access only the forced span's offsets and margin for
        # a requested question/passage, regardless of the runner's other metadata.
        receipts[key] = {"chars": p["chars"], "margin": round(p["margin"], 7)}
    require(required.keys() == receipts.keys() and len(receipts) == freeze["unique_eligible_inference_inputs"],
            "Incomplete prospective prediction set")
    return rows, receipts, panel.sha(raw_predictions)


def decide_examples(rows, sources, tokenizer, receipts):
    active = {}
    for frozen, (rebuilt, examples) in zip(rows, panel.panel_rows(sources, tokenizer), strict=True):
        require(frozen == rebuilt, "Source-to-frozen input mismatch for " + frozen["id"])
        for e in examples:
            index = (e["id"], e["population"], e["arm"])
            require(index not in active, "Duplicate scored arm")
            # This call receives no gold labels, original passage, population, arm,
            # split or question ID. Each call's lookup can serve only its own views.
            view_ids = {policy.input_key(e["question"], t) for t in policy.view_texts(e["units"])}
            def lookup(key):
                require(key in view_ids, "Cross-input read attempted")
                return receipts[key]
            decision = policy.decide(e["question"], e["units"], lookup)
            active[index] = (e, decision)
    return active


def normalized_f1(prediction, gold):
    p, g = prediction.split(), gold.split()
    intersection = sum((Counter(p) & Counter(g)).values())
    return 2 * intersection / (len(p) + len(g)) if intersection else 0.0


def evaluate(emitted, golds, original, added_unit):
    if emitted is None:
        return {"status": "withheld", "f1": 0.0, "answer_sha256": None, "unit": None,
                "added_zero_f1_absent_original": False}
    answer = emitted["answer"]
    require(answer == policy.normalize(emitted["text"]), "Normalized span mismatch")
    exact = answer in golds
    f1 = max(normalized_f1(answer, gold) for gold in golds)
    status = "exact" if exact else "partial" if f1 > 0 else "zero"
    absent = bool(answer) and (" " + answer + " ") not in (" " + original + " ")
    in_addition = added_unit is not None and added_unit == emitted["unit"]
    return {"status": status, "f1": f1, "answer_sha256": policy.digest(answer),
            "unit": emitted["unit"], "added_zero_f1_absent_original": status == "zero" and in_addition and absent}


def confidence_top_k(rows):
    ordered = sorted(rows, key=lambda row: (-row["first_margin"], row["first_input"]))
    k = sum(row["methods"]["candidate"]["status"] != "withheld" for row in ordered)
    return {r["id"] for r in ordered[:k]}


def make_decisions(active, sources, prediction_hash):
    calibration = [d for (e, d) in active.values() if e["population"] == "sorted" and e["split"] == "calibration"]
    cutoff = policy.fit_coverage(calibration)
    cutoff["applied_count_on_sorted_calibration"] = sum(policy.meets_cutoff(d, cutoff) for d in calibration)
    cutoff["fit_population"] = "sorted"
    cutoff["fit_split"] = "calibration"
    cutoff["predictions_sha256"] = prediction_hash
    cutoff["policy_sha256"] = panel.sha((HERE / "policy.py").read_bytes())
    public = []
    held_out = defaultdict(list)
    for (root, pop, arm), (e, d) in active.items():
        first = d["first"]
        golds = {policy.normalize(a) for a in e["answers"]}
        original = policy.normalize(sources[root]["clean"])
        args = (golds, original, e["added_unit"])
        forced = evaluate(first, *args)
        withheld = evaluate(None, *args)
        row = {
            "id": root, "population": pop, "arm": arm, "split": e["split"], "paragraph": e["paragraph"],
            "prior_id": e["prior_id"], "prior_paragraph": e["prior_paragraph"],
            "first_input": d["tie"], "first_margin": first["margin"], "view_agreement": d["view_agreement"],
            "second_margin": d["second"]["margin"], "strongest_local_margin": d["strongest_local"]["margin"],
            "second_answer_sha256": policy.digest(d["second"]["answer"]),
            "strongest_local_answer_sha256": policy.digest(d["strongest_local"]["answer"]),
            "first_forced": forced,
            "methods": {"candidate": evaluate(d["candidate"], *args),
                        "default": forced if first["margin"] > 0 else withheld,
                        "calibrated": forced if policy.meets_cutoff(d, cutoff) else withheld,
                        "always_withhold": withheld},
        }
        public.append(row)
        if e["split"] == "test":
            held_out[pop, arm].append(row)
    for group in held_out.values():
        for name, subset in (("equal_coverage", group), ("equal_coverage_disjoint", disjoint(group))):
            selected = confidence_top_k(subset)
            for r in subset:
                r["methods"][name] = r["first_forced"] if r["id"] in selected else r["methods"]["always_withhold"]
    return cutoff, public


def disjoint(rows):
    return [r for r in rows if not (r["prior_id"] or r["prior_paragraph"])]


def method_summary(values):
    n = len(values)
    counts = Counter(v["status"] for v in values)
    answered = n - counts["withheld"]
    wrong = counts["zero"] + counts["partial"]
    require(answered == counts["exact"] + wrong and n > 0, "Nonpartitioning outcomes")
    f1 = math.fsum(v["f1"] for v in values)
    utility = {str(cost): counts["exact"] - cost * wrong for cost in (1, 3, 10)}
    return {
        "n": n, "emissions": answered, "coverage": answered / n, "exact": counts["exact"],
        "wrong": wrong, "zero_f1": counts["zero"], "partial_f1": counts["partial"],
        "withheld": counts["withheld"],
        "selective_exact_accuracy": counts["exact"] / answered if answered else None,
        "selective_wrong_rate": wrong / answered if answered else None,
        "f1_sum": f1, "unconditional_f1": f1 / n,
        "unconditional_exact_rate": counts["exact"] / n, "unconditional_wrong_rate": wrong / n,
        "unconditional_zero_f1_rate": counts["zero"] / n,
        "added_zero_f1_absent_original": sum(v["added_zero_f1_absent_original"] for v in values),
        "utility_total": utility, "utility_per_question": {k: v / n for k, v in utility.items()},
    }


def vector(v):
    status = v["status"]
    return [int(status == "exact"), int(status in ("partial", "zero")), int(status == "zero"),
            int(status == "withheld"), v["f1"]]


def cluster_weights(rows):
    group_rows = defaultdict(list)
    for i, row in enumerate(rows):
        group_rows[row["paragraph"]].append(i)
    grouped = [indices for _, indices in sorted(group_rows.items())]
    # Each draw samples the observed number of paragraphs with replacement. Its
    # denominator counts all original questions in every sampled paragraph.
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indexes = rng.integers(0, len(grouped), size=(BOOTSTRAP_DRAWS, len(grouped)))
    n_by_group = np.array([len(indices) for indices in grouped])
    return grouped, indexes, n_by_group[indexes].sum(axis=1)


def comparison(rows, baseline, weights):
    baseline_values = [r["methods"][baseline] for r in rows]
    candidate_values = [r["methods"]["candidate"] for r in rows]
    transitions = {b: {a: 0 for a in STATUSES} for b in STATUSES}
    changed = 0
    changed_emitted = 0
    for before, after in zip(baseline_values, candidate_values):
        transitions[before["status"]][after["status"]] += 1
        differs = before["answer_sha256"] != after["answer_sha256"]
        changed += differs
        changed_emitted += differs and before["status"] != "withheld" and after["status"] != "withheld"
    delta = np.array([vector(v) for v in candidate_values]) - np.array([vector(v) for v in baseline_values])
    grouped, indexes, denominator = weights
    group_sums = np.array([delta[indices].sum(axis=0) for indices in grouped])
    observed = delta.mean(axis=0)
    ci = {}
    for j, name in enumerate(METRICS):
        boot = group_sums[:, j][indexes].sum(axis=1) / denominator
        lo, hi = np.quantile(boot, [0.025, 0.975])
        ci[name] = {"sum_difference": float(delta[:, j].sum()), "mean_difference": float(observed[j]),
                    "lower95": float(lo), "upper95": float(hi)}
    t = transitions
    wrong = ("partial", "zero")
    return {
        "baseline_to_candidate": transitions, "changed_normalized_output": changed,
        "changed_normalized_answer_among_both_emitting": changed_emitted,
        "exact_recovered_from_wrong": sum(t[b]["exact"] for b in wrong),
        "exact_recovered_from_withheld": t["withheld"]["exact"],
        "exact_lost_to_wrong": sum(t["exact"][a] for a in wrong),
        "exact_lost_to_withholding": t["exact"]["withheld"],
        "new_wrong_from_exact": sum(t["exact"][a] for a in wrong),
        "new_wrong_from_withheld": sum(t["withheld"][a] for a in wrong),
        "wrong_suppressed_to_withheld": sum(t[b]["withheld"] for b in wrong),
        "wrong_corrected_to_exact": sum(t[b]["exact"] for b in wrong),
        "exact_assertions_gained": sum(t[b]["exact"] for b in ("partial", "zero", "withheld")),
        "exact_assertions_lost": sum(t["exact"][a] for a in ("partial", "zero", "withheld")),
        "wrong_assertions_gained": sum(t[b][a] for b in ("exact", "withheld") for a in wrong),
        "wrong_assertions_removed": sum(t[b][a] for b in wrong for a in ("exact", "withheld")),
        "zero_f1_assertion_gained": sum(t[b]["zero"] for b in ("exact", "partial", "withheld")),
        "zero_f1_assertion_removed": sum(t["zero"][a] for a in ("exact", "partial", "withheld")),
        "candidate_minus_baseline": ci,
    }


def group_summary(rows, is_disjoint):
    names = [*METHODS, "equal_coverage"]
    fixed = "equal_coverage"
    if is_disjoint:
        # Preserve the full-test selections as a sensitivity and also form an
        # exactly matched K within the restricted cohort for the risk comparison.
        names.append("equal_coverage_disjoint")
        fixed = "equal_coverage_disjoint"
    weights = cluster_weights(rows)
    methods = {name: method_summary([r["methods"][name] for r in rows]) for name in names}
    require(methods["candidate"]["emissions"] == methods[fixed]["emissions"], "Unequal coverage in fixed-K comparison")
    return {"n": len(rows), "original_paragraphs": len(weights[0]),
            "methods": methods,
            "comparisons": {name: comparison(rows, name, weights) for name in names if name != "candidate"}}


def panel_description(rows):
    output = {}
    for pop in panel.POPULATIONS:
        by_split = defaultdict(list)
        missing = Counter()
        for r in rows:
            d = r["populations"][pop]
            if d["status"] == "eligible":
                by_split[r["split"]].append(r)
            else:
                missing[d["status"]] += 1
        cal, test = by_split["calibration"], by_split["test"]
        cal_p = {r["paragraph"] for r in cal}
        test_p = {r["paragraph"] for r in test}
        require(cal_p.isdisjoint(test_p), "Calibration and test share a target paragraph")
        cal_d, test_d = {r["donor"] for r in cal}, {r["donor"] for r in test}
        report = {
            "exclusions": dict(missing), "n_calibration_per_arm": len(cal), "n_test_per_arm": len(test),
            "calibration_target_paragraphs": len(cal_p), "test_target_paragraphs": len(test_p),
            "shared_target_paragraphs": 0, "calibration_donor_paragraphs": len(cal_d),
            "test_donor_paragraphs": len(test_d), "shared_donor_paragraphs": len(cal_d & test_d),
            "test_roots_with_calibration_donor": sum(r["donor"] in cal_d for r in test),
            "test_donor_used_as_calibration_target": len(test_d & cal_p),
            "test_target_used_as_calibration_donor": len(test_p & cal_d),
        }
        if pop == "matched":
            for split, group in by_split.items():
                slots, location = Counter(), Counter()
                for r in group:
                    arms = r["populations"][pop]["arms"]
                    s = arms["authored"]["added_unit"]
                    require(s == arms["control"]["added_unit"], "Matched slot disagreement")
                    slots[s] += 1
                    loc = "first" if s == 0 else "last" if s == len(arms["clean"]["local"]) else "interior"
                    location[loc] += 1
                report[split + "_insertion_slots"] = dict(slots)
                report[split + "_insertion_locations"] = dict(location)
        output[pop] = report
    return output


def summarize(rows, decisions, cutoff, prediction_hash):
    groups = defaultdict(list)
    for r in decisions:
        groups[r["population"], r["arm"], r["split"]].append(r)
    report = {
        "predictions_sha256": prediction_hash, "policy_sha256": cutoff["policy_sha256"],
        "cutoff": cutoff, "panel": panel_description(rows),
        "bootstrap": {"draws": BOOTSTRAP_DRAWS, "seed": BOOTSTRAP_SEED,
                      "group": "original_paragraph_sha256", "weighting": "drawn_original_questions",
                      "direction": "candidate_minus_named_baseline", "interval": "percentile_0.025_0.975"},
        "calibration": {}, "held_out": {},
    }
    for pop in panel.POPULATIONS:
        report["calibration"][pop] = {}
        report["held_out"][pop] = {}
        for arm in panel.ARMS:
            cal = groups[pop, arm, "calibration"]
            test = groups[pop, arm, "test"]
            report["calibration"][pop][arm] = {m: method_summary([r["methods"][m] for r in cal]) for m in METHODS}
            report["held_out"][pop][arm] = {"all": group_summary(test, False),
                                             "earlier_target_disjoint": group_summary(disjoint(test), True)}
    return report


def publish(path, data):
    # A retry can fill missing files after an interruption. Publish each complete
    # file atomically, without replacing an already-published different result.
    with NamedTemporaryFile(dir=path.parent, prefix="." + path.name + "-", delete=False) as temp:
        staged = Path(temp.name)
        try:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            try:
                os.link(staged, path)
            except FileExistsError:
                require(path.read_bytes() == data, "Published output differs for " + path.name)
        finally:
            staged.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("export", "verify"))
    ap.add_argument("--inputs", type=Path, required=True)
    ap.add_argument("--tokenizer", type=Path, required=True)
    ap.add_argument("--evidence", type=Path, default=HERE / "evidence")
    args = ap.parse_args()
    rows, receipts, predictions_hash = load_receipts(args.evidence)
    require(panel.sha(args.tokenizer.read_bytes()) == panel.TOKENIZER_SHA256, "Tokenizer integrity")
    sources = panel.load_sources(args.inputs)
    tokenizer = Tokenizer.from_file(str(args.tokenizer))
    active = decide_examples(rows, sources, tokenizer, receipts)
    cutoff, decisions = make_decisions(active, sources, predictions_hash)
    result = summarize(rows, decisions, cutoff, predictions_hash)
    payloads = {"cutoff.json": json_bytes(cutoff),
                "decisions.jsonl": "".join(panel.canonical(d) + "\n" for d in decisions).encode(),
                "summary.json": json_bytes(result)}
    pending = []
    for name, data in payloads.items():
        path = args.evidence / name
        if args.action == "verify" or path.exists():
            require(path.read_bytes() == data, "Published output differs for " + name)
        else:
            pending.append((path, data))
    for path, data in pending:
        publish(path, data)
    print(json.dumps({name: panel.sha(data) for name, data in payloads.items()}, sort_keys=True))


if __name__ == "__main__":
    main()
