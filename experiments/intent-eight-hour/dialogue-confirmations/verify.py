"""Independently check the frozen SGD sources, case sample, and recorded scores.

Run against an existing source cache. All output contains only counts or digests.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
STRATA = ("positive", "reject", "affirm_unchanged")
ACCEPT = {"AFFIRM", "SELECT", "AFFIRM_INTENT"}
REJECT = {"NEGATE", "NEGATE_INTENT", "REQUEST_ALTS"}
POINT = {"this", "that", "those", "same", "first", "second", "third", "former", "latter", "last"}
PROPOSE = {"OFFER", "CONFIRM", "REQUEST"}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def words(text):
    return re.findall(r"[^\W_]+", str(text).casefold())


def normalized(text):
    return " ".join(words(text))


def contains_alias(utterance, aliases):
    padded = " " + utterance + " "
    return any(" " + alternative + " " in padded for alternative in aliases)


def check_inputs(cache):
    manifest = json.loads((HERE / "sources.json").read_bytes())["files"]
    test_paths = [f"test/dialogues_{n:03d}.json" for n in range(1, 35)]
    train_paths = [f"train/dialogues_{n:03d}.json" for n in range(1, 128)]
    train_paths.sort(key=lambda path: digest("SGD-utterance-gate-20261202|" + path))
    expected = set(test_paths + train_paths[:24] + ["test/schema.json", "train/schema.json", "README.md", "LICENSE.txt"])
    require(set(manifest) == expected, "Manifest does not cover the preregistered files.")
    for path, expected_value in manifest.items():
        file = cache / path
        size = file.stat().st_size
        require(size == expected_value["bytes"], f"Length differs at {path}")
        hashed = hashlib.sha1(f"blob {size}\0".encode())
        with file.open("rb") as handle:
            while chunk := handle.read(262144):
                hashed.update(chunk)
        require(hashed.hexdigest() == expected_value["git_blob"], f"Git blob mismatch at {path}")
    return test_paths, len(expected)


@dataclass(frozen=True)
class Candidate:
    dialogue: str
    turn: int
    service: str
    slot: str
    stratum: str
    change: str
    old: frozenset
    new: frozenset
    proposals: frozenset
    at_risk: bool
    nearest_copy: bool
    six_copy: bool

    @property
    def key(self):
        return f"{self.dialogue}|{self.turn}|{self.service}|{self.slot}"


def aliases(values):
    return frozenset(filter(None, map(normalized, values)))


def prior_proposals(turn, service, valid_slots):
    by_slot = defaultdict(set)
    for frame in turn["frames"]:
        if frame["service"] != service:
            continue
        for act in frame["actions"]:
            if act["act"] not in PROPOSE or act["slot"] not in valid_slots:
                continue
            raw = act["values"]
            canonical = act["canonical_values"]
            require(len(raw) == len(canonical), "Unaligned system action values.")
            for surface, standard in zip(raw, canonical):
                surface, standard = normalized(surface), normalized(standard)
                if surface or standard:
                    by_slot[act["slot"]].add((surface or standard, standard or surface))
    return by_slot


def dialogue_cases(dialogue, schema, broad_controls, populations):
    turns = dialogue["turns"]
    utterances = [normalized(turn["utterance"]) for turn in turns]
    last_state = {}
    for index, turn in enumerate(turns):
        if turn["speaker"] != "USER":
            continue
        populations["user_turns"] += 1
        for frame in turn["frames"]:
            service = frame["service"]
            state = {slot: aliases(values) for slot, values in frame["state"]["slot_values"].items()}
            state = {slot: forms for slot, forms in state.items() if forms}
            previous = last_state.get(service, {})
            last_state[service] = state
            if index == 0 or turns[index - 1]["speaker"] != "SYSTEM":
                continue
            reply = utterances[index]
            tokens = reply.split()
            if len(tokens) > 8:
                continue
            populations["short_user_service_frames_with_system_predecessor"] += 1
            actions = {action["act"] for action in frame["actions"]}
            reject = bool(actions & REJECT)
            accepted = bool(actions & ACCEPT) or ("INFORM" in actions and bool(POINT.intersection(tokens)))
            if not (reject or accepted):
                continue
            changed = {slot for slot, forms in state.items() if forms.isdisjoint(previous.get(slot, ()))}
            removed = set(previous) - set(state)
            proposals = prior_proposals(turns[index - 1], service, schema[service])
            if accepted and not reject and changed:
                populations["short_positive_frames_with_addition_or_disjoint_replacement"] += 1
            if changed or removed:
                if accepted and not reject:
                    for slot in sorted(changed):
                        target = state[slot]
                        if contains_alias(reply, target):
                            continue
                        require(slot in schema[service], "State contains a slot outside its service schema.")
                        older = previous.get(slot, frozenset())
                        offers = frozenset(proposals.get(slot, ()))
                        yield Candidate(dialogue["dialogue_id"], index, service, slot, "positive",
                                        "replacement" if older else "addition", older, target, offers,
                                        any(older.isdisjoint(pair) for pair in offers),
                                        contains_alias(utterances[index - 1], target),
                                        any(contains_alias(u, target) for u in utterances[max(0, index - 6):index]))
                continue
            stratum = "reject" if reject else "affirm_unchanged"
            broad_controls[stratum] += 1
            for slot, pairs in proposals.items():
                if any(contains_alias(reply, forms) for forms in pairs):
                    continue
                old = previous.get(slot, frozenset())
                risk = any(old.isdisjoint(forms) for forms in pairs)
                yield Candidate(dialogue["dialogue_id"], index, service, slot, stratum,
                                "unchanged", old, frozenset(), frozenset(pairs), risk, False, False)


def rebuild(cache, test_paths):
    schema = {s["service_name"]: {slot["name"] for slot in s["slots"]}
              for s in json.loads((cache / "test/schema.json").read_bytes())}
    train_services = {s["service_name"] for s in json.loads((cache / "train/schema.json").read_bytes())}
    all_ids = set()
    selected = {}
    broad = Counter()
    eligible = Counter()
    eligible_dialogues = Counter()
    eligible_risk = Counter()
    eligible_frames = Counter()
    eligible_changes = Counter()
    buckets = Counter()
    populations = Counter()
    system_frames = {}
    for path in test_paths:
        for dialogue in json.loads((cache / path).read_bytes()):
            did = dialogue["dialogue_id"]
            require(did not in all_ids, f"Duplicate source dialogue ID {did}")
            all_ids.add(did)
            bucket = int(digest("SGD-bucket-20261202|" + did), 16) % 4
            stratum = ("positive", "positive", "reject", "affirm_unchanged")[bucket]
            buckets[stratum] += 1
            for index, turn in enumerate(dialogue["turns"]):
                if turn["speaker"] == "SYSTEM":
                    for service in {frame["service"] for frame in turn["frames"]}:
                        offers = prior_proposals(turn, service, schema[service])
                        system_frames[did, index, service] = frozenset(offers)
            cases = list(dialogue_cases(dialogue, schema, broad, populations))
            keys = [case.key for case in cases]
            require(len(keys) == len(set(keys)), f"Duplicate source case key in dialogue {did}")
            eligible.update(case.stratum for case in cases)
            eligible_frames.update(item[0] for item in {(c.stratum, c.turn, c.service) for c in cases})
            eligible_changes.update((c.stratum, c.change) for c in cases)
            eligible_dialogues.update({case.stratum for case in cases})
            eligible_risk.update(case.stratum for case in cases if case.at_risk)
            assigned = [case for case in cases if case.stratum == stratum]
            if assigned:
                chosen = min(assigned, key=lambda case: digest("SGD-case-20261202|" + case.key))
                selected[chosen.key] = chosen
        del dialogue
    counts = {
        "source_dialogues": len(all_ids),
        "populations": dict(populations),
        "assigned_dialogues": dict(buckets),
        "case_key_sha256": digest("\n".join(sorted(selected)) + "\n"),
        "strata": {},
        "positive_copy_coverage": {
            "nearest": sum(case.nearest_copy for case in selected.values()),
            "six": sum(case.six_copy for case in selected.values()),
        },
    }
    for stratum in STRATA:
        cases = [case for case in selected.values() if case.stratum == stratum]
        counts["strata"][stratum] = {
            "eligible_targets": eligible[stratum],
            "eligible_frames": eligible_frames[stratum],
            "eligible_at_risk": eligible_risk[stratum],
            "eligible_change": {change: count for (group, change), count in eligible_changes.items() if group == stratum},
            "eligible_dialogues": eligible_dialogues[stratum],
            "selected": len(cases),
            "selected_seen_service": sum(case.service in train_services for case in cases),
            "selected_change": dict(sorted(Counter(case.change for case in cases).items())),
        }
        if stratum != "positive":
            counts["strata"][stratum].update({
                "broad_unchanged_frames": broad[stratum],
                "selected_at_risk": sum(case.at_risk for case in cases),
            })
    return selected, train_services, system_frames, counts


def inventory_coverage(cache, selected):
    """Find allowed donors for each selected gold alias without materializing a text search index."""
    donors = {}
    for case in selected.values():
        for value in case.new:
            donors.setdefault((case.service, case.slot, value), set())

    def record(service, slot, raw, donor):
        values = donors.get((service, slot, normalized(raw)))
        # Two distinct donors suffice to establish leave-one-dialogue-out coverage.
        if values is not None and len(values) < 2:
            values.add(donor)

    for split in ("train", "test"):
        for service in json.loads((cache / split / "schema.json").read_bytes()):
            for slot in service["slots"]:
                for value in slot.get("possible_values", ()):
                    record(service["service_name"], slot["name"], value, None)
    source_files = json.loads((HERE / "sources.json").read_bytes())["files"]
    for path in sorted(source_files):
        if "/dialogues_" not in path:
            continue
        for dialogue in json.loads((cache / path).read_bytes()):
            donor = dialogue["dialogue_id"] if path.startswith("test/") else None
            for turn in dialogue["turns"]:
                if turn["speaker"] != "SYSTEM":
                    continue
                for frame in turn["frames"]:
                    for action in frame["actions"]:
                        for value in (*action["values"], *action["canonical_values"]):
                            record(frame["service"], action["slot"], value, donor)
        del dialogue
    return {
        key: any(donors[case.service, case.slot, value] - {case.dialogue} for value in case.new)
        for key, case in selected.items()
    }


METHODS = {"prior", "current", "nearest", "longer", "structured", "gated_nearest", "gated_longer",
           "gated_structured", "swapped_gated_nearest", "swapped_gated_structured"}
OUTCOMES = ("correct_update", "wrong_update", "keep")


def check_frame(recorded, report):
    populations = report["populations"]
    expected = {
        "bucket_dialogues": report["assigned_dialogues"],
        "totals": {"dialogues": report["source_dialogues"], "user_turns": populations["user_turns"],
                   "short_user_service_frames_with_system_predecessor": populations["short_user_service_frames_with_system_predecessor"]},
        "strata": {},
    }
    for key, counts in report["strata"].items():
        destination = {k: counts[k] for k in ("eligible_targets", "eligible_frames", "eligible_at_risk")}
        destination.update({"eligible_" + change: n for change, n in counts["eligible_change"].items()})
        destination["eligible_dialogues_before_bucket"] = counts["eligible_dialogues"]
        destination["selected_dialogues"] = counts["selected"]
        if key == "positive":
            name = "short_positive_frames_with_addition_or_disjoint_replacement"
            destination[name] = populations[name]
        else:
            destination["broad_unchanged_frames_before_proposal_condition"] = counts["broad_unchanged_frames"]
        expected["strata"][key] = destination
    require(recorded == expected, "Recorded frame counts differ from source reconstruction.")


def case_groups(case, seen):
    yield case.stratum
    yield case.stratum + ("_seen_service" if seen else "_unseen_service")
    if case.stratum == "positive":
        yield "positive_" + case.change
    elif case.at_risk:
        yield case.stratum + "_at_risk"


def score(prediction, prior, gold):
    if not prediction or prediction & prior:
        return "keep"
    if prediction & gold:
        return "correct_update"
    return "wrong_update"


def check_bootstrap(positive_deltas, recorded):
    import numpy as np

    deltas = np.array(positive_deltas)
    n = len(deltas)
    require(recorded["n"] == n, "Primary denominator differs.")
    require(recorded["gains"] == int(np.sum(deltas > 0)), "Primary gain count differs.")
    require(recorded["losses"] == int(np.sum(deltas < 0)), "Primary loss count differs.")
    require(recorded["difference"] == float(deltas.sum()) / n, "Primary difference differs.")
    rng = np.random.default_rng(729341)
    bootstrap = []
    for offset in range(0, 10000, 37):
        indices = rng.integers(n, size=(min(37, 10000 - offset), n))
        bootstrap.extend(deltas[indices].sum(axis=1) / n)
    interval = np.percentile(bootstrap, [2.5, 97.5]).tolist()
    require(interval == recorded["bootstrap_95"], "Primary bootstrap interval differs.")


def check_results(directory, selected, train_services, system_frames, inventory, report):
    check_frame(json.loads((directory / "frame.json").read_bytes()), report)
    summary = json.loads((directory / "summary.json").read_bytes())
    rows = json.loads((directory / "cases.json").read_bytes())
    keys = {row["id"] for row in rows}
    require(len(rows) == len(keys) and keys == set(selected), "Missing, unexpected, or duplicate case ID.")
    require(len({row["dialogue_id"] for row in rows}) == len(rows), "Repeated dialogue in results.")
    tallies = defaultdict(lambda: defaultdict(Counter))
    group_sizes = Counter()
    gates = Counter()
    coverage = Counter()
    positive_deltas = []
    for row in rows:
        case = selected[row["id"]]
        did = case.dialogue
        seen = case.service in train_services
        prior = set(map(digest, case.old))
        gold = set(map(digest, case.new))
        proposals = {digest(value) for pair in case.proposals for value in pair}
        canonicals = {canonical for _, canonical in case.proposals}
        expected = {
            "dialogue_id": did, "turn": case.turn, "stratum": case.stratum, "change": case.change,
            "service": case.service, "slot": case.slot, "at_risk": case.at_risk, "seen_service": seen,
            "prior_sha256": sorted(prior), "gold_sha256": sorted(gold), "original_proposal_sha256": sorted(proposals),
            "preceding_proposal_unique_canonicals": len(canonicals), "literal_last_system": case.nearest_copy,
            "literal_last_six": case.six_copy, "inventory_has_gold": inventory[case.key],
        }
        for field, value in expected.items():
            require(row[field] == value, f"Recorded {field} differs at {case.key}")
        donor = row["donor"]
        if donor:
            key = donor["dialogue_id"], donor["turn"], case.service
            require(key in system_frames and key[0] != did, f"Invalid swap source at {case.key}")
            matched = (case.slot in system_frames[key]) == bool(proposals)
            require(matched == donor["proposal_presence_matched"], f"Swap presence flag differs at {case.key}")
            coverage["available_donors"] += 1
            coverage["proposal_presence_matched"] += matched
        outcomes = row["outcomes"]
        require(set(outcomes) == METHODS, f"Method inventory differs at {case.key}")
        scores = {}
        candidates = {}
        for method, evaluation in outcomes.items():
            hashes = evaluation["prediction_sha256"]
            values = set(hashes)
            require(hashes == sorted(values) and all(re.fullmatch("[0-9a-f]{64}", h) for h in values),
                    f"Invalid prediction digests at {case.key} for {method}")
            scores[method] = score(values, prior, gold)
            candidates[method] = values
            require(evaluation["result"] == scores[method], f"Score differs at {case.key} for {method}")
        require(not candidates["prior"], f"Prior baseline wrote a value at {case.key}")
        structured = candidates["current"] or (proposals if len(canonicals) == 1 else set())
        require(candidates["structured"] == structured, f"Proposal grounding differs at {case.key}")
        gate = row["gate_open"]
        prob = row["gate_probability"]
        require(0 <= prob <= 1, f"Invalid gate probability at {case.key}")
        if abs(prob - 0.5) > 1e-10:
            require(gate == (prob >= 0.5), f"Binary gate differs at {case.key}")
        for method in ("nearest", "longer", "structured"):
            require(candidates["gated_" + method] == (candidates[method] if gate else set()),
                    f"Gating differs at {case.key} for {method}")
        if candidates["current"]:
            require(candidates["nearest"] == candidates["current"], f"Current evidence lost at {case.key}")
        if candidates["nearest"]:
            require(candidates["longer"] == candidates["nearest"], f"Nearest evidence lost at {case.key}")
        for method in ("gated_nearest", "gated_structured"):
            swapped = candidates["swapped_" + method]
            if not gate:
                require(not swapped, f"Negative gate passed a swapped value at {case.key}")
            if donor and gate and candidates["current"]:
                require(swapped == candidates["current"], f"Swap changed explicit current evidence at {case.key}")
            if donor:
                coverage[method + "_proposal_differs_after_swap"] += candidates[method] != swapped
        for group in case_groups(case, seen):
            group_sizes[group] += 1
            gates[group] += gate
            for method in METHODS:
                tallies[group][method][scores[method]] += 1
        if case.stratum == "positive":
            positive_deltas.append(int(scores["gated_nearest"] == "correct_update") - int(scores["prior"] == "correct_update"))
            coverage["positives_without_immediate_proposal"] += not proposals
            for field in ("literal_last_system", "literal_last_six", "inventory_has_gold"):
                coverage[field] += expected[field]
    require(set(group_sizes) == set(summary["strata"]), "Result subgroup inventory differs.")
    for group, aggregate in summary["strata"].items():
        expected_methods = {
            method: {outcome: counts[outcome] for outcome in OUTCOMES} for method, counts in tallies[group].items()
        }
        require(aggregate == {"n": group_sizes[group], "gate_open": gates[group], "methods": expected_methods},
                f"Aggregate result differs for {group}")
    require(dict(coverage) == summary["coverage"], "Coverage / swap diagnostics differ.")
    check_bootstrap(positive_deltas, summary["primary"])
    return {
        "verified_case_rows": len(rows),
        "verified_prediction_outcomes": len(rows) * len(METHODS),
        "verified_subgroups": len(group_sizes),
        "verified_method_outcome_cells": len(group_sizes) * len(METHODS) * len(OUTCOMES),
        "primary": summary["primary"],
        "coverage": dict(coverage),
        "scope": "Source reconstruction, frozen sample, inventory coverage, proposal grounding, scoring of recorded prediction digests, subgroup counts and paired bootstrap. Text-retriever predictions and gate probabilities are recorded model outputs.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--sources-only", action="store_true", help="Check files and reconstruct source eligibility only.")
    parser.add_argument("--results", type=Path, default=HERE / "results")
    parser.add_argument("--output", type=Path, help="Optionally write the audit summary as JSON.")
    args = parser.parse_args()
    test_paths, files = check_inputs(args.cache)
    selected, train_services, system_frames, report = rebuild(args.cache, test_paths)
    inventory = inventory_coverage(args.cache, selected)
    report["positive_inventory_coverage"] = sum(inventory.values())
    report["verified_source_files"] = files
    if not args.sources_only:
        report["results"] = check_results(args.results, selected, train_services, system_frames, inventory, report)
    rendered = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(rendered)
    print(rendered, end="")


if __name__ == "__main__":
    main()
