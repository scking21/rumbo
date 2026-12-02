"""Single-turn, gold-preserving wording interventions on disjoint synthetic histories."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import benchmark as b

START = 2_560_000_000
N = 24_000
MODELS = ("nearest_relation", "field_nearest", "anchored_replay")
TRACK = ("exact", "wrong_assertion", "needless_review")
PAIRS = (("familiar-original", 1, 0), ("same-original", 2, 0), ("familiar-same", 1, 2))
FROZEN_BENCHMARK = "4ab208c5216a069c002fcf121906975b8f23770afd246249090c6cc895b09f45"


def encoded(x):
    return json.dumps(x, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pick(seed, label, choices):
    k = hashlib.sha256(f"dispatch-reword-v1/{seed}/{label}".encode()).digest()
    return choices[int.from_bytes(k, "big") % len(choices)]


def payload_string(e, contents):
    if all(e.payload):
        worker, site, day = e.payload
        strings = (f"{worker} at {site} on {day}", f"{day} at {site} with {worker}",
                   f"{site} on {day} with {worker}")
        hits = [v for v in strings if v in contents]
        if len(hits) != 1:
            raise ValueError("cannot uniquely retain the original slot phrase")
        return hits[0]
    return next((v for v in e.payload if v), "")


def change_text(seed, index, utterance, event, style):
    prefix, content = utterance.split(" — ", 1)
    values = {"p": payload_string(event, content), "o": event.option, "d": event.delegate}
    original_forms = b.FORMS[event.operation][style]
    originals = [f.format(**values) for f in original_forms]
    if originals.count(content) != 1:
        raise ValueError("original turn did not match exactly one authored form")
    alternate = originals[1-originals.index(content)]
    familiar_form = pick(seed, f"familiar-form-{index}", b.FORMS[event.operation][(style+1) % len(b.STYLES)])
    return prefix + " — " + familiar_form.format(**values), prefix + " — " + alternate


def indicators(actual, gold):
    score = b.outcome(gold, actual)
    return (score.startswith("correct_"), score in ("wrong_value", "unsupported_assert"), score == "needless_review")


def selected_counts(metrics, sample_mode, gold, predictions):
    for model in MODELS:
        arms = [indicators(arm[model], gold) for arm in predictions]
        for comparison, newer, older in PAIRS:
            for k, metric in enumerate(TRACK):
                d = int(arms[newer][k]) - int(arms[older][k])
                metrics[f"selected/{sample_mode}/{model}/{comparison}/{metric}/{d}"] += 1


def compute(start, n):
    if sha(HERE.parent/"benchmark.py") != FROZEN_BENCHMARK:
        raise ValueError("benchmark differs from the frozen parent study")
    counts = Counter()
    digest = hashlib.sha256()
    witnesses = {}
    for seed in range(start, start+n):
        case, events, family, style = b.make_case(seed)
        obs = b.observations(b.parse_turns(case))
        gold = b.gold(events, case["owners"], case["ticket"])
        baseline, acts = b.predictions(case, obs, style)
        baseline = {m: baseline[m] for m in MODELS}
        mistyped = [i for i, (event, guess) in enumerate(zip(events, acts)) if event.operation != guess]
        uniform = pick(seed, "uniform-turn", range(len(obs)))
        target = pick(seed, "mistyped-turn", mistyped) if mistyped else None
        counts[f"cell/{family}/{b.STYLES[style]}"] += 1
        counts["histories"] += 1
        counts["histories_with_mistype"] += int(target is not None)
        digest.update(encoded({"seed": seed, "case": case, "gold": gold, "baseline": baseline,
                               "uniform": uniform, "mistyped": target}) + b"\n")
        for i, event in enumerate(events):
            before = acts[i]
            wrong_act = event.operation != before
            speaker, ticket, sig, slots = obs[i]
            old_text = case["turns"][i][1]
            rewrite = change_text(seed, i, old_text, event, style)
            variant_predictions = []
            new_acts = []
            for text in rewrite:
                prefix, content = text.split(" — ", 1)
                sig2, slots2 = b.extract(content)
                if slots2 != slots or prefix != old_text.split(" — ", 1)[0]:
                    raise ValueError("intervention changed slot values or ticket prefix")
                changed = list(obs)
                changed[i] = (speaker, ticket, sig2, slots2)
                # Cross-check the optimized path against full public transcript parsing on sampled turns.
                if i == uniform:
                    edited_turns = list(case["turns"])
                    edited_turns[i] = (speaker, text)
                    reparsed = b.observations(b.parse_turns({**case, "turns": edited_turns}))
                    if changed != reparsed:
                        raise ValueError("optimized manipulation changed another observation")
                pred, labels = b.predictions(case, changed, style)
                variant_predictions.append({m: pred[m] for m in MODELS})
                new_acts.append(labels[i])
            familiar, same = variant_predictions
            row = {"turn": i, "source_act": event.operation, "parsed_acts": (before, *new_acts),
                   "familiar_text": rewrite[0], "same_register_text": rewrite[1],
                   "familiar_predictions": familiar, "same_register_predictions": same}
            digest.update(encoded(row)+b"\n")
            counts["turns"] += 1
            counts[f"act/{event.operation}/all"] += 1
            counts[f"act/{event.operation}/original_mistyped"] += int(wrong_act)
            counts[f"act/{event.operation}/familiar_correct"] += int(new_acts[0] == event.operation)
            counts[f"act/{event.operation}/same_correct"] += int(new_acts[1] == event.operation)
            if not wrong_act and new_acts[0] == event.operation:
                counts["null/correct_to_correct"] += 1
                counts["null/correct_to_correct_different"] += int(familiar != baseline)
            if ticket != case["ticket"]:
                counts["null/parallel_ticket"] += 1
                counts["null/parallel_ticket_different"] += int(familiar != baseline or same != baseline)
            if wrong_act:
                counts[f"act/{event.operation}/familiar_repaired_act"] += int(new_acts[0] == event.operation)
                counts[f"act/{event.operation}/same_repaired_act"] += int(new_acts[1] == event.operation)
                old, new = indicators(baseline["anchored_replay"], gold), indicators(familiar["anchored_replay"], gold)
                for k, metric in enumerate(TRACK):
                    counts[f"act/{event.operation}/familiar_{metric}/{int(new[k])-int(old[k])}"] += 1
                category = None
                if not old[0] and new[0]:
                    category = "corrected_exact"
                elif old[0] and not new[0]:
                    category = "lost_exact"
                elif not old[1] and new[1]:
                    category = "introduced_wrong_assertion"
                elif before != new_acts[0] and baseline == familiar and ticket == case["ticket"]:
                    category = "changed_act_same_decisions"
                if category and category not in witnesses:
                    witnesses[category] = {"seed": seed, "family": family, "register": b.STYLES[style],
                                           "case": case, "gold": gold, "original_predictions": baseline, **row}
            if i == uniform:
                selected_counts(counts, "uniform", gold, (baseline, familiar, same))
            if i == target:
                selected_counts(counts, "mistyped", gold, (baseline, familiar, same))
    if counts["null/correct_to_correct_different"] or counts["null/parallel_ticket_different"]:
        raise ValueError("an implementation null control failed")
    for mode, denom in (("uniform", n), ("mistyped", counts["histories_with_mistype"])):
        for model in MODELS:
            for pair, _, _ in PAIRS:
                for metric in TRACK:
                    prefix = f"selected/{mode}/{model}/{pair}/{metric}/"
                    if sum(counts[prefix+str(k)] for k in (-1,0,1)) != denom:
                        raise ValueError("selected-opportunity denominator mismatch")
    return {"schema": 1, "seed_interval": [start, start+n], "digest_sha256": digest.hexdigest(),
            "counts": dict(sorted(counts.items()))}, witnesses


def delta(c, prefix):
    loss, stable, gain = (c.get(prefix+str(k), 0) for k in (-1,0,1))
    n = loss+stable+gain
    if n < 2:
        return "n/a"
    d = (gain-loss)/n
    sd = math.sqrt(max(0., (gain+loss-n*d*d)/(n*(n-1))))
    lo, hi = max(-1.,d-1.96*sd), min(1.,d+1.96*sd)
    return f"{100*d:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}]"


def render(res):
    c = res["counts"]
    n, turns = c["histories"], c["turns"]
    missed = sum(c.get(f"act/{op}/original_mistyped",0) for op in b.FORMS)
    lines = ["# Single-turn wording interventions", "",
             f"The study rewrote one turn at a time in {n:,} disjoint dispatch histories. The held-out "
             f"speech-act classifier originally misidentified {missed:,} of {turns:,} turns. "
             f"{c['histories_with_mistype']:,} histories contained a misidentified turn.", "",
             "For anchored replay, expressing one randomly chosen turn in familiar wording changed exact decisions by "
             f"{delta(c, 'selected/uniform/anchored_replay/familiar-original/exact/')} percentage points and "
             f"needless reviews by {delta(c, 'selected/uniform/anchored_replay/familiar-original/needless_review/')} points. "
             f"The change in wrong assertions was {delta(c, 'selected/uniform/anchored_replay/familiar-original/wrong_assertion/')} points. "
             "The brackets give approximate 95% intervals.",
             "", "## One selected turn per original", "",
             "Each entry gives the paired percentage-point change and its approximate 95% interval across original histories. "
             "Positive values mean the named outcome became more frequent. The uniform sample chooses a turn before looking at its "
             "classification or answer. The mistyped sample requires an observed act error and uses the corresponding smaller denominator.",
             "", "| Turn selection | Model | Text comparison | Exact decision | Wrong assertion | Needless review |",
             "| --- | --- | --- | ---: | ---: | ---: |"]
    for mode in ("uniform", "mistyped"):
        for model in MODELS:
            for pair, _, _ in PAIRS:
                prefix = f"selected/{mode}/{model}/{pair}/"
                vals = [delta(c, prefix+metric+"/") for metric in TRACK]
                lines.append("| "+" | ".join([mode, model, pair, *vals])+" |")
    lines += ["", "Familiar wording uses a different register represented in training. Same-register wording uses the "
              "other authored held-out phrasing for the same act. Each pair preserves the original stated participants, "
              "ticket, slot-bearing phrase, chronology and latent gold.", "",
              "## Every originally misclassified turn", "",
              "The counts below intervene separately on each turn. Changes in exact decisions concern anchored replay. "
              "Counts across turns may include the same original conversation multiple times.", "",
              "| True act | Total turns | Mistyped | Familiar form fixed act | Same-register form fixed act | Exact gained | Exact lost | Wrong assertions removed | Wrong assertions introduced |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for op in b.FORMS:
        keys = ("all","original_mistyped","familiar_repaired_act","same_repaired_act","familiar_exact/1",
                "familiar_exact/-1","familiar_wrong_assertion/-1","familiar_wrong_assertion/1")
        lines.append("| "+op+" | "+" | ".join(f"{c.get(f'act/{op}/{k}',0):,}" for k in keys)+" |")
    lines += ["", f"On {c['null/correct_to_correct']:,} turns whose original and familiar wording both parsed to the "
              "true act, all three structured decisions were unchanged. On "
              f"{c['null/parallel_ticket']:,} turns about a different ticket, both interventions preserved every structured decision. "
              "These nulls check parser and scope invariance.", "",
              "The interventions use the true act to construct meaning-preserving paraphrases. They explain how recognition "
              "errors can affect a decision in this generator. The finite template inventory, known slot dictionary, supplied "
              "initial owners and repeated authorship constrain transfer to other conversations. The intervals describe variation "
              "across generated histories and omit uncertainty about other authors or semantics.",
              "", "In witness 2,560,000,013, a speaker offers two different bookings under the same option label and the "
              "ticket owner chooses that label. The original model asks for review. Rewording only the first offer makes it "
              "recognizable while the superseding offer is still missed. The model then asserts the older booking.", "",
              "The witness file contains the first observed example of each listed outcome pattern in ascending seed and turn order. "
              "The full result digest includes both replacement texts and all three structured predictions for every manipulated turn.",
              "", "Run the following from this diagnostic directory to regenerate the study.", "", "```sh",
              "python3 -B intervene.py verify", "```", ""]
    return "\n".join(lines).encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("run","verify"))
    args = p.parse_args()
    began_wall, began_cpu = time.monotonic_ns(), time.process_time_ns()
    res, witnesses = compute(START, N)
    ended_wall, ended_cpu = time.monotonic_ns(), time.process_time_ns()
    material = {"summary.json": encoded(res)+b"\n", "witnesses.json": encoded(witnesses)+b"\n",
                "RESULTS.md": render(res)}
    hashes = {k: hashlib.sha256(v).hexdigest() for k,v in material.items()}
    static = {"source_sha256": sha(Path(__file__)), "benchmark_sha256": FROZEN_BENCHMARK,
              "protocol_sha256": sha(HERE/"PROTOCOL.md"), "artifact_sha256": hashes,
              "originals": N, "single_turn_pairs": res["counts"]["turns"], "digest_sha256": res["digest_sha256"]}
    if args.mode == "run":
        for name, data in material.items():
            (HERE/name).write_bytes(data)
        audit = {**static, "cpu_ns": ended_cpu-began_cpu, "wall_ns": ended_wall-began_wall}
        (HERE/"audit.json").write_bytes(encoded(audit)+b"\n")
    else:
        audit = json.loads((HERE/"audit.json").read_bytes())
        if any(audit.get(k) != v for k,v in static.items()):
            raise ValueError("audit reproduction mismatch")
        for name, data in material.items():
            if (HERE/name).read_bytes() != data:
                raise ValueError("reproduction mismatch: " + name)
    print(json.dumps({**static, "verification_or_run_cpu_s": round((ended_cpu-began_cpu)/1e9,3),
                      "verification_or_run_wall_s": round((ended_wall-began_wall)/1e9,3)}, sort_keys=True))


if __name__ == "__main__":
    main()
