"""Run finite development checks on the frozen source; never reads timed-run outputs."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import experiment as e

HERE = Path(__file__).resolve().parent
TRAIN = 120260601
TEST = 120260602
N = 2400
METRIC = "correct"
QUEUE_RE = re.compile(r"\b(?:" + "|".join(e.QUEUES) + r")\b")
RECODE = dict(zip(e.QUEUES, (*e.QUEUES[1:], e.QUEUES[0])))

def recode(text):
    return QUEUE_RE.sub(lambda m: RECODE[m[0]], text)

def apply_policies(v):
    targets = (v.named_project,) if v.named_project else v.projects
    scoped, strict = e.evidence_decisions(v, targets)
    return {"summary": e.summary_decision(v.request, targets, v.summary),
            "latest": e.latest_decision(v.request, v.history), "scoped": scoped, "owner_first": strict}

def rolling_snapshot(history):
    saved = {}
    for note in history:
        kind, val, _, _ = e.read(note.text)
        if kind in ("suggest", "set"):
            saved[note.project] = val
        if kind in ("clear", "indirect"):
            saved.pop(note.project, None)
    return tuple(saved.items())

def verify_aggregates(a):
    n = a["count"]
    assert sum(g["count"] for g in a["by_family"].values()) == n
    for p in e.POLICIES:
        fields = a["totals"][p]
        assert sum(fields[k] for k in ("correct","unsupported_actions","unnecessary_questions")) == n
        assert fields["source_correct"] <= fields["source_eligible"] == n - a["expected_ask"]
        for k in fields:
            assert fields[k] == sum(g["policies"][p][k] for g in a["by_family"].values())
    for group in [a, *a["by_family"].values()]:
        for l, r in e.PAIRINGS:
            cells = group["paired"][f"{l}_vs_{r}"]
            assert sum(cells.values()) == group["count"]
            policies = group.get("policies", a["totals"])
            assert cells["left_only"] + cells["both_correct"] == policies[l]["correct"]
            assert cells["right_only"] + cells["both_correct"] == policies[r]["correct"]
    for policy, f in a["first_failures"].items():
        row = e.replay(f["seed"], f["index"])
        assert row["decisions"][policy]["action"] == f["actual"] != row["expected"]["action"]
        assert f["expected"] == row["expected"]["action"]
        for i in range(f["index"]):
            _, _, gold, guesses = e.evaluate(f["seed"], i)
            assert guesses[policy].action == gold.action

def run():
    receipt = json.loads((HERE/"source-freeze.json").read_text())
    assert hashlib.sha256((HERE/"experiment.py").read_bytes()).hexdigest() == receipt["sha256"]
    a = e.batch(TEST,N)
    verify_aggregates(a)
    assert e.batch(TEST,24) == e.batch(TEST,24)
    for bad in [(-1,1),(2**64,1),(True,3),(1,0),(1,e.MAX_COUNT+1),(1,1.5)]:
        try:
            e.batch(*bad)
        except ValueError:
            continue
        raise AssertionError(f"unexpectedly accepted {bad}")
    counts = {f: Counter() for f in e.FAMILIES}
    global_train = Counter()
    for i in range(N):
        fam, _, gold, _ = e.evaluate(TRAIN, i)
        counts[fam][gold.action] += 1
        global_train[gold.action] += 1
    by_family_guess = {f: totals.most_common(1)[0][0] for f,totals in counts.items()}
    constant_guess = global_train.most_common(1)[0][0]
    checked = Counter()
    shortcuts = Counter()
    summary_cuts = Counter()
    variants = Counter()
    queue_support = {f: set() for f in e.FAMILIES}
    fingerprints = set()
    family_guess_correct = Counter()
    for i in range(N):
        fam, v, records, current = e.make_case(TEST, i)
        gold = e.oracle(v, records, current)
        decisions = apply_policies(v)
        queue_support[fam].add(gold.action)
        family_guess_correct[fam] += (gold.action == by_family_guess[fam])
        shortcuts["global_train_mode"] += (gold.action == constant_guess)
        shortcuts["family_train_mode"] += (gold.action == by_family_guess[fam])
        shortcuts["always_ask"] += (gold.action == e.ASK)
        shortcuts["first_queue_in_history"] += (next((m[0] for note in v.history
            if (m := QUEUE_RE.search(note.text))), e.ASK) == gold.action)
        assert all(n.day < v.today for n in v.history)
        assert all(x.day < y.day for x, y in zip(v.history, v.history[1:]))
        assert len({n.ref for n in v.history}) == len(v.history)
        fingerprints.add(hashlib.sha256(json.dumps(asdict(v), sort_keys=True).encode()).digest())

        # Lossless renaming changes the expected queue and output text, never the decision logic or witness.
        wrapped = replace(v, request=recode(v.request), history=tuple(replace(n,text=recode(n.text)) for n in v.history),
                          summary=tuple((p, RECODE[q]) for p,q in v.summary))
        renamed_records = [replace(r,value=RECODE.get(r.value,r.value)) for r in records]
        renamed_gold = e.oracle(wrapped, renamed_records, RECODE.get(current, current))
        assert renamed_gold == replace(gold,action=RECODE.get(gold.action,gold.action))
        for policy, renamed in apply_policies(wrapped).items():
            original = decisions[policy]
            assert renamed == replace(original,action=RECODE.get(original.action, original.action))
        checked["queue_permutations"] += 1

        # Permuting candidate-project presentation gives identical answers and source sets.
        reverse_catalog = replace(v,projects=tuple(reversed(v.projects)))
        assert apply_policies(reverse_catalog) == decisions
        assert e.oracle(reverse_catalog,records,current) == gold
        checked["catalog_order_permutations"] += 1
        stripped = replace(v,history=())
        empty = apply_policies(stripped)
        assert empty["summary"] == decisions["summary"]
        for p in ("scoped","owner_first","latest"):
            assert empty[p] == (e.Answer(current, ("current",)) if current else e.Answer(e.ASK))
        checked["history_withheld"] += 1

        targets = (v.named_project,) if v.named_project else v.projects
        for cut_name,hist in [("empty",()),("first_note",v.history[:1]),("latest_snapshot",v.history)]:
            guess=e.summary_decision(v.request,targets,rolling_snapshot(hist))
            summary_cuts[cut_name] += (guess.action == gold.action)
        if fam == "indirect_approval":
            # Evaluate exactly the public witness offered by a cited note. The generator always
            # puts binding acceptance after its proposal, and never follows it with a new owner route.
            acceptance = next(n for n in v.history if n.speaker==v.requester and e.read(n.text)[0]=="indirect")
            link=e.read(acceptance.text)[1]
            note=next(n for n in v.history if n.ref==link and n.project==acceptance.project and n.day<acceptance.day)
            kind,val,_,_=e.read(note.text)
            assert kind=="suggest"
            variants["linked_cases"] += 1
            variants["one_proposal_cache_correct"] += decisions["scoped"].action==gold.action
            variants["explicit_note_lookup_correct"] += (val==gold.action and
                tuple(sorted((note.ref,acceptance.ref)))==gold.sources)
    assert len(fingerprints)==N
    assert all(set(e.QUEUES).issubset(s) for s in queue_support.values())
    assert 0 < variants["one_proposal_cache_correct"] < variants["linked_cases"]
    control=a["by_family"]["strict_precedence_control"]
    assert control["policies"]["owner_first"]["correct"]==0
    assert control["policies"]["scoped"]["correct"]==control["count"]
    support={f:len(s - {e.ASK}) for f,s in queue_support.items()}
    # Alternate finite family mixes. Values are means of observed per-family accuracy.
    mixes={"uniform":{f:1 for f in e.FAMILIES},
           "explicit_half":{f:11 if f=="explicit_current" else 1 for f in e.FAMILIES},
           "indirect_half":{f:11 if f=="indirect_approval" else 1 for f in e.FAMILIES},
           "delegated_half":{f:11 if f=="strict_precedence_control" else 1 for f in e.FAMILIES}}
    weighted={}
    for label,weights in mixes.items():
        weighted[label]={p:round(sum(w*a["by_family"][f]["policies"][p]["correct"]/a["by_family"][f]["count"]
                                     for f,w in weights.items())/sum(weights.values()),5) for p in e.POLICIES}
    return {"source_sha256":receipt["sha256"],"development_train_seed":TRAIN,"development_test_seed":TEST,
            "count_per_partition":N,"unique_serialized_public_test_histories":len(fingerprints),
            "distinct_action_queues_by_family":support,"invariance_checks":dict(checked),
            "heldout_shortcut_correct":dict(shortcuts),"family_training_mode":by_family_guess,
            "shortcut_correct_by_family":dict(family_guess_correct),"summary_cutoff_correct":dict(summary_cuts),
            "summary_registered_correct":a["totals"]["summary"]["correct"],"linked_note_diagnostic":dict(variants),
            "alternate_family_mix_accuracy":weighted,"development_totals":a["totals"],
            "first_failure_replays":len(a["first_failures"]),"paired_and_range_checks":"passed"}

if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
