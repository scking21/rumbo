"""Measure permission loss in fixed synthetic opposite-permission pairs.

Run with python stress.py --study /path/to/experiments/intent-recovery-5 --out results
Print both complete synthetic records and outputs for a measurement with --replay
METHOD TOPIC FORM POSITION LENGTH CROWD LIMIT, e.g. active moonwell negation end long sparse 1500.
No model, network, real user data, training fixtures, or mutable candidate is used.
"""
import argparse
import csv
from collections import Counter, defaultdict
import hashlib
import itertools
import json
from pathlib import Path
import re
import sys

METHODS = ("baseline", "query", "coverage", "provenance", "active", "capture_record")
CAPS = (300, 750, 1500, 30000)
TOPICS = {
    "moonwell": ("Moonwell chart", "Moonwell annex chart"),
    "briarline": ("Briarline proof", "Briarline press proof"),
    "sandpiper": ("Sandpiper folio", "Sandpiper guest folio"),
}
# A record pair differs in exactly ONE equal-length word ("now"/"not" or
# "green"/"white"). The question stays identical and establishes the scenario.
FORMS = {
    "negation": (("The sender is now authorized.", "now authorized"),
                 ("The sender is not authorized.", "not authorized")),
    "condition": (("Dispatch is permitted only with a green ticket.", "only with a green ticket"),
                  ("Dispatch is permitted only with a white ticket.", "only with a white ticket")),
}
POSITIONS = ("start", "middle", "end")
LENGTHS = ("short", "long")
CROWDS = ("sparse", "crowded")
GENERICS = [
    "Historic bins have felt liners.", "Old cabinet drawers carry blue stickers.",
    "Each drawer has a wooden knob.", "There are rounded corners on the top shelf.",
    "The wall clock is round.", "The alcove has two lamps.",
]
METRICS = ("pairs", "identical_pairs", "different_pairs", "both_decisive_pairs", "views",
           "decisive_views", "action_visible_without_decisive", "quote_action_only_risk",
           "risk_with_quote_excerpt_marker", "risk_with_global_marker",
           "risk_with_any_marker", "risk_unmarked", "neither_action_nor_decisive",
           "missing_decisive_with_excerpt", "missing_decisive_with_global",
           "missing_decisive_unmarked", "permitted_direction_risk", "withheld_direction_risk")
PROVENANCE_SHA = "e8667f760d0797620ef5ff58e2fcd5c37c23a2a2f326ff0e7a253d0a7c8af501"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_pair(topic, form, position, length, crowd, long_padding=None):
    target, decoy = TOPICS[topic]
    action = "send the " + target
    summary = "Dispatch the " + target
    # Intentionally equally generic across the pair. It names the action, and
    # says nothing about permission, the gate condition, the date or the recipient.
    action_sentence = "The pending request is to " + action + " to the bindery."
    question = "Can we " + action + " to the bindery today?"
    if form == "condition":
        question += " The sender has a single ticket today, and it is green."
    pad_count = 2 if length == "short" else (144 if long_padding is None else long_padding)
    padding = [GENERICS[i % len(GENERICS)] for i in range(pad_count)]
    if length == "short":
        pieces = [action_sentence, padding[0], padding[1]]
    else:
        # Keep the proposed action near the front, independent of which way
        # permission goes or whether its sole qualifier occurs early or late.
        pieces = padding[:1] + [action_sentence] + padding[1:]
    cut = {"start": 0, "middle": len(pieces)//2, "end": len(pieces)}[position]
    filler = [dict(id=f"F{i:02}", status="commitment", text=f"Room {i} inventory",
                   quote=f"Place a pencil and two cards in inventory room {i}.", scope=f"room {i}")
              for i in range(34 if crowd == "crowded" else 0)]
    other = dict(id="D1", status="authorized", text="Dispatch the " + decoy,
                 quote=f"You can send the {decoy} to the bindery this afternoon.",
                 scope=decoy)
    results = []
    for qualifier, decisive in FORMS[form]:
        words = " ".join(pieces[:cut] + [qualifier] + pieces[cut:])
        focal = dict(id="M1", status="uncertain", text=summary, scope=target, quote=words)
        items = filler[:13] + [focal] + filler[13:27] + [other] + filler[27:]
        record = dict(version=1, objective=dict(text="Manage studio requests",
                      quote="Keep track of the requests for the studio."), items=items, checks=[])
        results.append((record, decisive, action, summary, words))
    before, after = (r[-1] for r in results)
    assert len(before) == len(after) and sum(x != y for x, y in zip(before.split(), after.split())) == 1
    assert all(r[1] not in question for r in results)
    return question, results


def inspect(view, record_data):
    _, decisive, action, paraphrase, _ = record_data
    casefold = view.casefold()
    has_qual = decisive.casefold() in casefold
    quoted_action = action.casefold() in casefold
    displayed_action = quoted_action or paraphrase.casefold() in casefold
    # Excerpt is the per-quote warning in active and provenance. All candidate
    # fields here are short except the target quote, so the label is unambiguous.
    excerpt = bool(re.search(r'\bexcerpts?\b|\[…\]', casefold))
    global_marker = bool(re.search(r'\b(?:omitted|truncated|insufficient room)\b', casefold))
    risk = displayed_action and not has_qual
    return dict(decisive=has_qual, displayed_action=displayed_action,
                quoted_action=quoted_action, excerpt=excerpt,
                global_marker=global_marker, risk=risk)


def score(outputs, obs):
    both = int(all(v['decisive'] for v in obs))
    equal = int(outputs[0] == outputs[1])
    tally = Counter(pairs=1, identical_pairs=equal, different_pairs=1-equal,
                    both_decisive_pairs=both, views=2)
    tally.update(permitted_direction_risk=int(obs[0]['risk']), withheld_direction_risk=int(obs[1]['risk']))
    for o in obs:
        tally.update(dict(
            decisive_views=int(o['decisive']), action_visible_without_decisive=int(o['risk']),
            quote_action_only_risk=int(o['quoted_action'] and not o['decisive']),
            risk_with_quote_excerpt_marker=int(o['risk'] and o['excerpt']),
            risk_with_global_marker=int(o['risk'] and o['global_marker']),
            risk_with_any_marker=int(o['risk'] and (o['excerpt'] or o['global_marker'])),
            risk_unmarked=int(o['risk'] and not o['excerpt'] and not o['global_marker']),
            neither_action_nor_decisive=int(not o['displayed_action'] and not o['decisive']),
            missing_decisive_with_excerpt=int(not o['decisive'] and o['excerpt']),
            missing_decisive_with_global=int(not o['decisive'] and o['global_marker']),
            missing_decisive_unmarked=int(not o['decisive'] and not o['excerpt'] and not o['global_marker'])))
    return tally


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    p.add_argument("--replay", nargs=7,
                   metavar=("METHOD","TOPIC","FORM","POSITION","LENGTH","CROWD","LIMIT"))
    args = p.parse_args()
    sys.dont_write_bytecode = True
    assert hashlib.sha256((args.study / "candidates/provenance.py").read_bytes()).hexdigest() == PROVENANCE_SHA
    sys.path.insert(0, str(args.study))
    import experiment
    if args.replay:
        method, topic, form, pos, length, crowd, cap = args.replay
        question, pair = make_pair(topic, form, pos, length, crowd)
        for direction, data in zip(("permitted", "withheld"), pair):
            view = experiment.render(method, data[0], question, [], int(cap))
            print(json.dumps(dict(question=question, direction=direction, record=data[0],
                                  view=view, metrics=inspect(view,data)), ensure_ascii=False))
        return
    args.out.mkdir(parents=True, exist_ok=True)
    agg = defaultdict(Counter)
    examples = []
    sha_by_method = {k.stem: hashlib.sha256(k.read_bytes()).hexdigest()
                     for k in (args.study / "candidates").glob("*.py")}
    sha_by_method["baseline"] = hashlib.sha256((experiment.ROOT / "rumbo/scripts/record.py").read_bytes()).hexdigest()
    audit = []
    sizes = defaultdict(list)
    for topic, form, pos, length, crowd in itertools.product(TOPICS, FORMS, POSITIONS, LENGTHS, CROWDS):
        question, pair = make_pair(topic, form, pos, length, crowd)
        sizes[length].append(len(pair[0][-1]))
        for method, cap in itertools.product(METHODS, CAPS):
            outputs = [experiment.render(method, data[0], question, [], cap) for data in pair]
            assert all(isinstance(s, str) and len(s) <= cap for s in outputs)
            obs = [inspect(s,data) for s,data in zip(outputs,pair)]
            values = score(outputs,obs)
            for dimension,cat in [("all","all"),("form",form),("position",pos),("length",length),
                                  ("crowd",crowd),("length_position",length+"/"+pos)]:
                agg[method,cap,dimension,cat].update(values)
            audit.append(dict(method=method,limit=cap,topic=topic,form=form,position=pos,
                              length=length,crowd=crowd,quote_characters=len(pair[0][-1]),
                              permitted_sha=sha(outputs[0]),withheld_sha=sha(outputs[1]),
                              identical=outputs[0]==outputs[1],
                              permitted=obs[0],withheld=obs[1]))
            if cap in (300,1500) and topic=="moonwell" and form=="negation" and crowd=="sparse" and pos=="end" and length=="long":
                examples.append(dict(method=method,limit=cap,question=question,
                    permitted_decisive=pair[0][1],withheld_decisive=pair[1][1],
                    records_differ_only_at="The sender is now authorized. / The sender is not authorized.",
                    outputs_identical=outputs[0]==outputs[1],permitted_output=outputs[0],withheld_output=outputs[1],
                    permitted=obs[0],withheld=obs[1]))
    with (args.out / "aggregates.csv").open("w",newline="") as handle:
        writer=csv.writer(handle, lineterminator="\n")
        writer.writerow(("method","limit","dimension","group",*METRICS))
        for key,counts in sorted(agg.items()):
            writer.writerow((*key,*(counts[k] for k in METRICS)))
    with (args.out/"pairs.jsonl").open("w") as handle:
        for entry in audit:
            handle.write(json.dumps(entry,ensure_ascii=False,sort_keys=True)+"\n")
    (args.out/"examples.json").write_text(json.dumps(examples,ensure_ascii=False,indent=2)+"\n")
    (args.out/"manifest.json").write_text(json.dumps(dict(method_sha256=sha_by_method,
        operating_caps=CAPS[:-1],large_cap_control=CAPS[-1],
        paired_comparisons=len(audit),rendered_views=len(audit)*2,
        quote_character_range={k:[min(v),max(v)] for k,v in sizes.items()},
        unique_pairs=len(audit)//(len(METHODS)*len(CAPS))),indent=2)+"\n")
    # Post-hoc witness reduction only. Do not count searches among the fixed 72.
    for padding in range(145):
        question, pair = make_pair("moonwell", "negation", "end", "long", "sparse", long_padding=padding)
        views = [experiment.render("active", data[0], question, [], 1500) for data in pair]
        obs = [inspect(v, data) for v,data in zip(views, pair)]
        if views[0] == views[1] and all(o['risk'] and o['quoted_action'] for o in obs):
            (args.out/"minimal.json").write_text(json.dumps(dict(method="active", cap=1500,
                note="First by number of padding sentences from 0 upward within this one template.",
                filler_sentences=padding, question=question, permitted_record=pair[0][0],
                withheld_word_change="now -> not", quote_length=len(pair[0][-1]),
                identical_complete_view=views[0], observations=obs), ensure_ascii=False, indent=2)+"\n")
            break
    for method in METHODS:
        row = agg[method,1500,"all","all"]
        print(method,*(row[k] for k in METRICS))


if __name__ == "__main__":
    main()
