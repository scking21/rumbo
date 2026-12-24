"""Deterministic per-item artifact evaluation. Python 3.10+ standard library."""

import argparse
import csv
import itertools
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STAGES = dict(seed=2, redundant=3, label=4, date=5, revision=7, external=8)
POLICIES = ("never", "always", "revised", "draft")
COSTS = (10, 40, 80)


@dataclass(frozen=True)
class Rule:
    label: int
    date: int
    suffix: str

    def code_length(self):
        return 1 + self.label + 1 + self.date + (1, 2, 3, 3)[POLICIES.index(self.suffix)]


def rules(policies):
    return [Rule(*values) for values in itertools.product((0, 1), (0, 1), policies)]


# Stable order breaks ties in code length by the frozen grammar order.
GRAMMAR = sorted(rules(POLICIES), key=Rule.code_length)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def artifact(domain, name, day, edition):
    if domain == "filenames":
        suffix = "" if edition is None else f"_r{edition}"
        return f"{day}_{name}{suffix}.pdf"
    parsed = date.fromisoformat(day)
    stamp = f"{parsed.day} {MONTHS[parsed.month - 1]} {parsed.year}"
    suffix = "" if edition is None else f" (ed. {edition})"
    return f"{name} — {stamp}{suffix}"


def candidate_output(domain, rule, row):
    name, day = row[rule.label], row[2 + rule.date]
    attach = {"always": True, "never": False, "revised": row[4] > 1, "draft": row[5] == "draft"}
    edition = row[4] if attach[rule.suffix] else None
    return artifact(domain, name, day, edition)


def oracle(domain, world, row):
    # Independent rule interpretation; policies never receive the world or held-out answers.
    customer, project, signed, filed, revision, stage, shared = row
    name = customer if world.label == 0 else project
    day = signed if world.date == 0 else filed
    include = (world.suffix == "always" or (world.suffix == "draft" and stage == "draft")
               or (world.suffix == "revised" and revision > 1)
               or (world.suffix == "external" and shared == "external"))
    return artifact(domain, name, day, revision if include else None)


def clause_selector(catalog, clause):
    # Hand-coded inventory of the four explicit sentences. No general language parser.
    return None if not clause else catalog["clauses"].index(clause)


def fit(domain, catalog, clause, examples):
    label = clause_selector(catalog, clause)
    return [rule for rule in GRAMMAR if (label is None or rule.label == label)
            and all(candidate_output(domain, rule, row) == output for row, output in examples)]


def features(row):
    return row[0] == row[1], row[2] == row[3], row[4] > 1, row[5] == "draft", row[6] == "external"


def nearest_model(domain, catalog, clause, examples):
    # Infer field selectors globally. Let each demonstration independently include or omit its suffix.
    label = clause_selector(catalog, clause)
    pairs = sorted(itertools.product((0, 1), repeat=2), key=sum)
    for name, day in pairs:
        if label is not None and name != label:
            continue
        observed = []
        for row, output in examples:
            bare = artifact(domain, row[name], row[2 + day], None)
            full = artifact(domain, row[name], row[2 + day], row[4])
            if output not in (bare, full):
                break
            observed.append((features(row), output == full))
        else:
            return name, day, observed
    raise ValueError("Nearest-example field-and-optional-suffix representation cannot fit examples")


def predict_nearest(domain, model, row):
    name, day, examples = model
    target = features(row)
    def distance(example):
        return sum(a != b for a, b in zip(target, example[0]))
    _, attach = min(examples, key=distance)
    return artifact(domain, row[name], row[2 + day], row[4] if attach else None)


def predict(domain, candidates, nearest, row):
    outputs = [candidate_output(domain, rule, row) for rule in candidates]
    votes = Counter(outputs)
    # Counter.most_common breaks equal counts by insertion order (shortest rule here).
    best, support = votes.most_common(1)[0] if votes else (None, 0)
    decisions = {
        "shortest": outputs[0] if outputs else None,
        "nearest": predict_nearest(domain, nearest, row),
        "plurality": best,
        "unanimity": best if len(votes) == 1 else None,
    }
    for cost in COSTS:
        enough = 100 * (len(outputs) - support) <= cost * len(outputs)
        decisions[f"vote-{cost}"] = best if votes and enough else None
    return decisions, len(votes), len(candidates)


def evaluate(catalogs):
    counts = defaultdict(Counter)
    records = []
    for domain, catalog in catalogs.items():
        for world in rules((*POLICIES, "external")):
            stratum = "open" if world.suffix == "external" else "closed"
            for wording in ("examples", "explicit"):
                clause = "" if wording == "examples" else catalog["clauses"][world.label]
                for stage, end in STAGES.items():
                    examples = [(r, oracle(domain, world, r)) for r in catalog["examples"][:end]]
                    consistent = fit(domain, catalog, clause, examples)
                    nearest = nearest_model(domain, catalog, clause, examples)
                    for target_id, row in enumerate(catalog["targets"], start=1):
                        truth = oracle(domain, world, row)
                        predictions, distinct, n_rules = predict(domain, consistent, nearest, row)
                        for method, answer in predictions.items():
                            key = (stratum, wording, stage, method)
                            tally = counts[key]
                            status = "hold" if answer is None else "correct" if answer == truth else "wrong"
                            tally[status] += 1
                            tally["divergent_correct"] += int(distinct > 1 and status == "correct")
                            tally["unanimous_wrong"] += int(status == "wrong" and answer == predictions["unanimity"])
                            tally["no_fit"] += int(n_rules == 0)
                            records.append((stratum, domain, world.label, world.date, world.suffix,
                                            wording, stage, target_id, method, n_rules, distinct, truth, answer))
    return counts, records


METRICS = ["correct", "wrong", "hold", "divergent_correct", "unanimous_wrong", "no_fit"]
RESULT_FIELDS = ["stratum", "wording", "stage", "method", *METRICS, "wrong_per_commit",
                 *(f"loss_at_{cost}" for cost in COSTS)]
ITEM_FIELDS = ["stratum", "domain", "label_index", "date_index", "suffix", "wording", "stage",
               "target_id", "method", "consistent_rules", "distinct_outputs", "expected", "output"]


def table_rows(counts):
    for key, tally in counts.items():
        correct, wrong, hold = (tally[m] for m in ("correct", "wrong", "hold"))
        conditional = f"{wrong / (correct + wrong):.6f}" if correct + wrong else ""
        losses = [f"{(wrong + cost / 100 * hold) / (correct + wrong + hold):.6f}" for cost in COSTS]
        yield (*key, *(tally[m] for m in METRICS), conditional, *losses)


def save_csv(path, header, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def checks(catalogs, counts, records):
    assert len(records) == 2 * 20 * 2 * 6 * 8 * 7
    assert sum(r[-1] is None for r in records if r[0] == "closed" and r[8] == "shortest") == 0
    for (stratum, wording, stage, method), tally in counts.items():
        assert sum(tally[m] for m in ("correct", "wrong", "hold")) == (256 if stratum == "closed" else 64)
        if stage == "redundant":
            assert tally == counts[stratum, wording, "seed", method]
        if stratum == "closed" and method == "unanimity":
            assert tally["wrong"] == 0
            if stage in ("revision", "external"):
                assert tally["hold"] == 0
        if stratum == "open" and stage == "external":
            assert tally["no_fit"] == 64
            if method != "nearest":
                assert tally["hold"] == 64
    seed_records = {}
    for stratum, domain, label, day, suffix, wording, stage, item, method, n_rules, n_outputs, expected, answer in records:
        record_key = (domain, label, day, suffix, wording, item, method)
        if stage == "seed":
            seed_records[record_key] = n_rules, n_outputs, expected, answer
        if stage == "redundant":
            assert seed_records[record_key] == (n_rules, n_outputs, expected, answer)
        if wording == "explicit" and answer is not None:
            assert catalogs[domain]["targets"][item - 1][label] in answer
        if stratum == "closed" and stage in ("revision", "external"):
            assert n_rules == 1
    for domain, catalog in catalogs.items():
        source = catalog["examples"]
        # These two visibly indistinguishable requests require different outputs on the next project.
        left, right = Rule(0, 0, "never"), Rule(1, 1, "draft")
        assert [oracle(domain, left, r) for r in source[:3]] == [oracle(domain, right, r) for r in source[:3]]
        assert oracle(domain, left, catalog["targets"][1]) != oracle(domain, right, catalog["targets"][1])
        train_names = {name for row in source for name in row[:2]}
        assert not train_names.intersection(name for row in catalog["targets"] for name in row[:2])
    a = catalogs["filenames"]["targets"][3]
    assert oracle("filenames", Rule(1, 0, "external"), a) == "2026-03-05_Ferry_r1.pdf"
    b = catalogs["headings"]["targets"][6]
    assert oracle("headings", Rule(0, 1, "draft"), b) == "Health — 23 Jun 2026 (ed. 3)"
    assert counts["closed", "examples", "seed", "unanimity"]["hold"] > counts["closed", "explicit", "seed", "unanimity"]["hold"]
    assert counts["open", "examples", "revision", "unanimity"]["unanimous_wrong"] > 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=ROOT / "results.csv")
    parser.add_argument("--items", type=Path, help="Optional CSV of every prediction and exact artifact string")
    args = parser.parse_args()
    catalogs = json.loads((ROOT / "catalog.json").read_text(encoding="utf8"))
    counts, records = evaluate(catalogs)
    checks(catalogs, counts, records)
    save_csv(args.summary, RESULT_FIELDS, table_rows(counts))
    if args.items:
        save_csv(args.items, ITEM_FIELDS, records)
    print(f"{len(counts)} summary rows and {len(records)} artifact decisions verified")


if __name__ == "__main__":
    main()
