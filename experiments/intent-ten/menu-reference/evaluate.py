"""Replay without network access, API credentials, models or third-party packages."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from methods import menu_from, resolve, spoken

HERE = Path(__file__).resolve().parent
ARMS = ("latest", "consensus", "reply_bound", "reply_bound_stripped", "link_or_latest")
OUTCOMES = ("correct_choice", "wrong_choice", "missed_choice", "correct_clarify", "invented_choice")


def load(name):
    return [json.loads(line) for line in (HERE / name).read_text().splitlines()]


def frozen_hashes():
    result = {}
    for line in (HERE / "FROZEN.sha256").read_text().splitlines():
        expected, name = line.split()
        assert sha256((HERE / name).read_bytes()).hexdigest() == expected, name
        result[name] = expected
    return result


def choose(turns, link, arm):
    if arm == "reply_bound_stripped":
        return resolve(turns, None, "reply_bound")
    if arm == "link_or_latest":
        linked = [turn for turn in turns[:-1] if turn["uuid"] == link and menu_from(turn)]
        if len(linked) == 1:
            return resolve([linked[0], turns[-1]], None, "latest")
        return resolve(turns, None, "latest")
    return resolve(turns, link, arm)


def outcome(expected, actual):
    if expected is None:
        return "correct_clarify" if actual is None else "invented_choice"
    if actual is None:
        return "missed_choice"
    return "correct_choice" if actual == expected else "wrong_choice"


def count(results, arm):
    values = Counter(row["arms"][arm]["outcome"] for row in results)
    return {name: values[name] for name in OUTCOMES}


def paired_results(rows, group):
    selected = [row for row in rows if row["group"] == group]
    paired = [list(batch) for _, batch in itertools.groupby(selected, key=lambda r: r["family"])]
    assert all(len(pair) == 2 and pair[0]["expected"] != pair[1]["expected"] for pair in paired)
    return {arm: {
        "pairs": len(paired),
        "both_correct": sum(all(r["arms"][arm]["outcome"] == "correct_choice" for r in p) for p in paired),
        "both_correct_with_exact_card": sum(all(r["arms"][arm]["exact_choice_and_card"] for r in p) for p in paired),
    } for arm in ARMS}


def verify_design(cases, keys):
    for group in ("edge_flip", "menu_edit"):
        groups = defaultdict(list)
        for case, key in zip(cases, keys):
            if key["group"] == group:
                groups[key["family"]].append((case, key))
        for ((a, ka), (b, kb)) in groups.values():
            assert ka["expected"] != kb["expected"]
            if group == "edge_flip":
                assert a["turns"] == b["turns"] and a["reply_to"] != b["reply_to"]
            else:
                assert a["reply_to"] == b["reply_to"] and a["turns"][-1] == b["turns"][-1]
                diffs = [(x, y) for x, y in zip(a["turns"], b["turns"]) if x != y]
                assert len(diffs) == 1 and all(x["uuid"] == a["reply_to"] for x in diffs[0])
    pairs = [case for case, key in zip(cases, keys) if key["family"] == "same_menu_link"]
    assert pairs[0]["turns"] == pairs[1]["turns"] and pairs[0]["reply_to"] != pairs[1]["reply_to"]
    assert spoken(pairs[0]["turns"][1]) == spoken(pairs[0]["turns"][2])


def predictions(case):
    turns, link = case["turns"], case["reply_to"]
    rename = {t["uuid"]: sha256(("permute " + t["uuid"]).encode()).hexdigest()[:16] for t in turns}
    if link is not None and link not in rename:
        rename[link] = "not-present"
    renamed = [dict(turn, uuid=rename[turn["uuid"]]) for turn in turns]
    values = {}
    for arm in ARMS:
        label, sources = choose(turns, link, arm)
        assert choose(renamed, rename.get(link), arm) == (label, [rename[s] for s in sources])
        values[arm] = (label, sources)
    assert values["reply_bound_stripped"] == values["consensus"]
    return values


def production_probe(cli, transcript, labels):
    """Ask the actual Rumbo check CLI about contrary summaries of one spoken answer."""
    turns = deepcopy(transcript["turns"])
    if transcript["reply_to"]:
        turns[-1]["reply_to"] = transcript["reply_to"]
    observations = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        record_path, history = root / "record.json", root / "transcript.jsonl"
        history.write_text("".join(json.dumps(turn) + "\n" for turn in turns))
        true_quote = spoken(turns[-1])
        for label, quote in [*[(label, true_quote) for label in labels],
                             (labels[0], "I chose the striped wool sample.")]:
            record = {"version": 1, "objective": {"text": "Choose a sample", "quote": spoken(turns[0])},
                      "items": [{"id": "I1", "status": "commitment", "text": "Choose " + label,
                                 "quote": quote, "ref": turns[-1]["uuid"]}], "checks": []}
            record_path.write_text(json.dumps(record))
            proc = subprocess.run([sys.executable, str(cli), "check", "--record", str(record_path),
                                   "--transcript", str(history)], cwd=root, capture_output=True, text=True,
                                  env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            observations.append(dict(summary=record["items"][0]["text"], quote=quote, exit_code=proc.returncode,
                                     stdout=proc.stdout, stderr=proc.stderr))
    assert [entry["exit_code"] for entry in observations] == [0, 0, 1]
    return {"cli_sha256": sha256(cli.read_bytes()).hexdigest(), "checked_target": transcript["reply_to"],
            "outcomes": observations}


def run(cli):
    hashes = frozen_hashes()
    cases = load("turns.jsonl")
    predictions_by_case = [predictions(case) for case in cases]
    keys = load("key.jsonl")
    assert len(cases) == len(keys)
    verify_design(cases, keys)
    results = []
    for key, arms in zip(keys, predictions_by_case):
        row = dict(key, arms={})
        for arm, (label, sources) in arms.items():
            status = outcome(key["expected"], label)
            source = key["source"]
            row["arms"][arm] = dict(choice=label, cards=sources, outcome=status,
                                    exact_choice_and_card=(status == "correct_choice" and sources == [source])
                                    if source is not None else None)
        results.append(row)
    return {"hashes": hashes, "total": len(cases),
            "groups": {group: {arm: count([r for r in results if group == "all" or r["group"] == group], arm)
                                for arm in ARMS} for group in ("all", "edge_flip", "menu_edit", "controls")},
            "paired": {group: paired_results(results, group) for group in ("edge_flip", "menu_edit")},
            "production_probe": production_probe(cli, cases[0], [keys[0]["expected"], keys[1]["expected"]]),
            "cases": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, default=HERE.parents[2] / "rumbo/scripts/record.py")
    parser.add_argument("--out", type=Path, help="Default: print JSON")
    args = parser.parse_args()
    result = json.dumps(run(args.cli.resolve()), ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(result)
    else:
        sys.stdout.write(result)
