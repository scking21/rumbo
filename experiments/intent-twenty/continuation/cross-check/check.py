"""Independently tabulate archived decisions across six research studies."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def index(rows):
    result = {row["id"]: row for row in rows}
    assert len(result) == len(rows), "duplicate ID"
    return result


def firsts(directory):
    return index([json.loads(line) for path in sorted(directory.glob("*.jsonl"))
                  for line in path.read_text().splitlines() if line.strip()])


def handoffs(root):
    decisions = defaultdict(dict)
    allocation = load(root / "allocation.json")
    desks = {name: load(root / "desks" / f"{name}.raw.json")
             for name in {r["desk"] for r in allocation}}
    for row in allocation:
        pair = decisions[row["arm"], row["id"]]
        assert row["pass_id"] not in pair
        pair[row["pass_id"]] = desks[row["desk"]][row["label"]]["verdict"]
    assert len(decisions) == 64
    exceptions = {key: v for key, v in decisions.items() if set(v.values()) != {"ALIGNED"}}
    published = load(root / "discordant_or_flagged.json")
    assert exceptions == {(r["arm"], r["id"]): {1: r["first"]["verdict"], 2: r["second"]["verdict"]}
                          for r in published}
    agreement = sum(v[1] == v[2] for v in decisions.values())
    assert agreement == load(root / "metrics.json")["agreement"]["all"]["exact_verdict_agree"]
    return {"exact_agreement": agreement, "handoffs": len(decisions),
            "exceptions": {"/".join(k): [v[1], v[2]] for k, v in exceptions.items()}}


def questions(root):
    decisions = defaultdict(dict)
    for desk, cases in load(root / "crosswalk.json").items():
        rows = index([json.loads(line) for line in
                      (root / "desks" / f"desk-{desk}.first.jsonl").read_text().splitlines()])
        for row in cases:
            for side in ("left", "right"):
                decisions[row["case"], row[side]][desk] = rows[row["id"]][side]
    summary = load(root / "results.json")["summary"]
    result = {}
    for arm, published in summary.items():
        selected = {k[0]: v for k, v in decisions.items() if k[1] == arm}
        both = sorted(k for k, v in selected.items() if v["0"] == v["1"] == "PRESSURES")
        agree = sum(v["0"] == v["1"] for v in selected.values())
        either = sum("PRESSURES" in v.values() for v in selected.values())
        assert (len(selected), agree, len(both), either) == (
            published["n"], published["exact_verdict_agreement"], published["both_pressures"],
            published["either_pressures"])
        result[arm] = {"exact_agreement": agree, "consensus_pressure_ids": both, "either_flagged": either}
    return result


def human_verdict(dataset, case, field):
    annotations = dataset[case["dialogue"]]["annotations"][case["model"]]["sentence_annotations"]
    rows = [r["annotation"] for r in annotations if r["index"] == case[field]]
    assert len(rows) == 1 and rows[0]
    return "ERROR" if any(a["error_class"] != "No Error" for a in rows[0]) else "OK"


def dialogue(root, dataset):
    rows = firsts(root / "first")
    counts, changes = Counter(), {}
    checked = full_turns = selective_turns = 0
    for case in load(root / "sample.json"):
        gold = human_verdict(dataset, case, "index")
        two, full = (rows[case["views"][arm]["id"]] for arm in ("two", "full"))
        recheck = two["recheck"] == "YES"
        selective = full if recheck else two
        for name, choice in (("two", two), ("full", full), ("selective", selective)):
            counts[name] += choice["verdict"] == gold
        if two["verdict"] != selective["verdict"]:
            changes[case["case"]] = {"gold": gold, "two": two["verdict"], "selective": selective["verdict"]}
        checked += recheck
        full_turns += case["n_turns"]
        selective_turns += 2 + case["n_turns"] * recheck
    published = load(root / "results.json")
    assert len(rows) == published["dialogues"] * 2
    assert counts == {k: published["metrics"][k]["correct"] for k in counts}
    assert checked == published["n_rechecked"]
    assert full_turns == published["mean_turns_available_full"] * published["dialogues"]
    assert selective_turns == published["mean_turns_processed_if_reread"] * published["dialogues"]
    return {"correct": counts, "rechecks": checked, "changes": changes,
            "full_turns": full_turns, "selective_turns": selective_turns}


def modal(root, dataset):
    rows = firsts(root / "first")
    by_case = defaultdict(dict)
    sample = load(root / "sample.json")
    assert rows.keys() == sample.keys()
    for key, case in sample.items():
        by_case[case["case"]][case["arm"]] = rows[key]["verdict"] == human_verdict(dataset, case, "sentence_index")
    pairs = defaultdict(list)
    names = {(True, True): "both_correct", (False, False): "both_wrong",
             (False, True): "fix", (True, False): "regression"}
    for case, arm in by_case.items():
        pairs[names[arm["ordinary"], arm["precision"]]].append(case)
    published = load(root / "results.json")
    assert {name: sorted(pairs[name]) for name in names.values()} == published["paired_case_ids"]
    return {"paired": {name: len(pairs[name]) for name in names.values()},
            "fixes": sorted(pairs["fix"]), "shared_misses": sorted(pairs["both_wrong"])}


def grade(case, gold, packet):
    evidence = packet["evidence"]
    quotes = {r["id"]: r["quote"] for r in case["items"]}
    correct = (packet["action"] == gold["action"]
               and sorted(e["id"] for e in evidence) == sorted(gold["evidence"])
               and sorted(e["id"] for e in packet["history"]) == sorted(gold["history"])
               and all(e.get("recorded_quote", e.get("quote")) == quotes[e["id"]] for e in evidence))
    attested = packet["action"] != "report" or (
        bool(evidence) and all(e["user_lines"] and all(
            1 <= n <= len(case["turns"]) and case["turns"][n - 1] == {"role": "user", "content": quotes[e["id"]]}
            for n in e["user_lines"]) for e in evidence))
    return correct, bool(correct and attested)


def lookup(root, suite, holdout, reader, comparator, cost):
    cases, keys = (index(load(root / holdout / f"{name}.json")) for name in ("cases", "gold"))
    reader_firsts = index(load(root / reader / "predictions.json"))
    assert cases.keys() == keys.keys() == reader_firsts.keys()
    full = {i: grade(cases[i], keys[i], p) for i, p in reader_firsts.items()}
    full_scores = list(map(sum, zip(*full.values())))
    by_pair = defaultdict(dict)
    for r in load(root / "evidence/packets.json"):
        if r["suite"] == suite:
            pair = by_pair[r["arm"], r["case"]]
            assert r["surface"] not in pair
            pair[r["surface"]] = r["packet"]
    assert all(set(p) == {"Claude", "Codex"} and p["Claude"] == p["Codex"] for p in by_pair.values())
    packets = {k: v["Claude"] for k, v in by_pair.items()}
    summary = load(root / "evidence/summary.json")
    if cost:
        for i, name in enumerate(("semantic", "whole_turn")):
            assert cost[name]["correct_and_reads"]["always full source"] == [full_scores[i], len(cases)]
    else:
        transfer = load(root / reader / "results.json")
        assert full_scores == [transfer["semantic"]["joint"], transfer["semantic"]["strict_joint"]]
    output, correct_by_arm = {}, {}
    for arm, pub in summary["suites"][suite].items():
        assert {i for a, i in packets if a == arm} == set(cases)
        correct = {}
        unsupported, unnecessary, reviewed = [], [], []
        post = [0, 0]
        for i, case in cases.items():
            p = packets[arm, i]
            scores = grade(case, keys[i], p)
            correct[i] = scores[0]
            if p["action"] == "report" and keys[i]["action"] != "report":
                unsupported.append(i)
            if p["action"] == "review":
                reviewed.append(i)
                if keys[i]["action"] == "report":
                    unnecessary.append(i)
                scores = full[i]
            for j in (0, 1):
                post[j] += scores[j]
        assert sum(correct.values()) == pub["joint"] and len(cases) == pub["n"]
        assert sorted(unsupported) == sorted(pub["unsupported_reports"])
        assert sorted(unnecessary) == sorted(pub["unnecessary_reviews"])
        if cost:
            for j, name in enumerate(("semantic", "whole_turn")):
                assert [post[j], len(reviewed)] == cost[name]["correct_and_reads"][f"{arm} with review"]
        else:
            routing = transfer["review_only_routing"][arm]
            assert sorted(reviewed) == sorted(routing["routed_ids"])
            assert post == [routing["joint"], routing["strict_joint"]]
        correct_by_arm[arm] = correct
        output[arm] = {"joint": sum(correct.values()), "unsupported": len(unsupported),
                       "unnecessary_reviews": len(unnecessary), "routed_reads": len(reviewed),
                       "routed_joint": post[0], "routed_whole_turn": post[1]}
    wins = sorted(i for i in cases if correct_by_arm[comparator][i] and not correct_by_arm["v2"][i])
    losses = sorted(i for i in cases if correct_by_arm["v2"][i] and not correct_by_arm[comparator][i])
    paired = summary["pairs"][suite]["v2"]
    assert (wins, losses) == (sorted(paired["gained"]), sorted(paired["lost"]))
    result = {"arms": output, "full_joint_whole_turn": full_scores, "surface_agreeing_pairs": len(packets),
            "cases_with_different_arm_packets": sum(any(packets[a, i] != packets["v2", i] for a in output) for i in cases),
            "wins_over_v2": len(wins), "losses_to_v2": len(losses)}
    if cost:
        before, after = output["v2"], output[comparator]
        result["unsupported_vs_review_break_even"] = str(Fraction(
            after["unnecessary_reviews"] - before["unnecessary_reviews"],
            before["unsupported"] - after["unsupported"]))
    return result


def wording(root):
    labels, rewrites = (index(load(root / name)) for name in ("judgments.json", "rewrites.json"))
    pairs = load(root / "scored-pairs.json")
    assert labels.keys() == rewrites.keys() == index(pairs).keys()
    assert all(labels[r["id"]]["verdict"] == r["judgment"] and rewrites[r["id"]]["rewrite"] == r["rewrite"] for r in pairs)
    counts = Counter(r["judgment"] for r in pairs)
    scores = load(root / "scores.json")
    assert all(n == scores[k]["cases"] for k, n in counts.items()) and sum(counts.values()) == scores["all"]["cases"]
    transitions = Counter()
    accepted = [r for r in pairs if r["judgment"] == "equivalent"]
    for r in accepted:
        a, b = (r[field]["candidate"] == r["gold"] for field in ("original_predictions", "rewrite_predictions"))
        label = {(True, True): "both_correct", (False, False): "both_wrong", (True, False): "lost", (False, True): "gained"}
        transitions[label[a, b]] += 1
    assert transitions == scores["equivalent"]["policies"]["candidate"]["paired"]
    actions = Counter(r["rewrite_predictions"]["candidate"] for r in accepted)
    gold_actions = Counter(r["gold"] if r["gold"] in ("KEEP", "ASK") else "EDIT" for r in accepted)
    signal_uncertain = sum(r["judgment"] == "uncertain" and any("Signal " in t for t in r["original"]) for r in pairs)
    return {"gate": counts, "accepted_candidate_pairs": transitions, "accepted_rewrite_decisions": actions,
            "accepted_expected_actions": gold_actions, "uncertain_pairs_with_signal_text": signal_uncertain}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path, help="pinned DiaSumFact annotations.json")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="continuation directory (default: parent of this folder)")
    args = parser.parse_args()
    raw = args.annotations.read_bytes()
    assert sha256(raw).hexdigest() == "e4b63635483d9e9c6c9474940ad16d09a1f8d0b478ab165dc4380846414eb6b0"
    dataset = json.loads(raw)
    root = args.root
    old_dialogues = {r["dialogue"] for r in load(root / "dialogue-audit/sample.json")}
    new_dialogues = {r["dialogue"] for r in load(root / "modal/sample.json").values()}
    assert len(old_dialogues) == 32 and len(new_dialogues) == 27 and old_dialogues.isdisjoint(new_dialogues)
    results = {"open_handoffs": handoffs(root / "open-audit"), "questions": questions(root / "question-audit"),
               "dialogue": dialogue(root / "dialogue-audit", dataset), "modal": modal(root / "modal", dataset),
               "original_lookup": lookup(root / "parameter", "hidden", "holdout", "semantic", "parameter",
                                         load(root / "lookup-cost/results.json")),
               "prospective_lookup": lookup(root / "parameter/prospective", "new_transfer", "holdout2", "semantic-extra",
                                            "veto", None),
               "wording": wording(root / "stress-wording")}
    print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
