"""Evaluate and replay source-attributed fallback on held-out dialogue states."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import time
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "continuous-state"))
from frame import Frame, canonical, metrics, sha, words
from worker import ROOT, infer, model, passage, utc

VIEWS = ("preceding", "recent", "user_only")
STRATA = ("cleared", "replaced", "retained", "absent", "introduced")
POLICIES = ("latest", "six_turns", "unrestricted", "attributed", "agreement", "volume_control")


def sample(frame):
    pools = defaultdict(list)
    for unit in frame.units:
        pools[unit[5]].append(unit)
    pools = {s: iter(sorted(pool, key=lambda u: sha("fallback-heldout-v1|" + u[0])))
             for s, pool in pools.items()}
    counts, used, rows = Counter(), set(), []
    for _ in range(40):
        for stratum in STRATA:
            for unit in pools.get(stratum, ()):
                if unit[1] not in used:
                    rows.append(unit)
                    used.add(unit[1])
                    counts[stratum] += 1
                    break
    return rows


def inside_user(context, turns, start, end):
    pos = 0
    for role, text in turns:
        prefix = role.title() + ": "
        begin = pos + len(prefix)
        finish = begin + len(text)
        if context[pos:finish] != prefix + text:
            raise ValueError("Rendered turn does not match input")
        if begin <= start < end <= finish:
            return role == "USER"
        pos = finish + 1
    return False


def predict(unit, frame, engine, tokenizer, cache):
    question, views = frame.build(unit)
    observations = {}
    for view in VIEWS:
        context, dropped = passage(question, views[view], tokenizer)
        key = sha(canonical([question, context]))
        fresh = key not in cache
        timing = (0, 0)
        if fresh:
            cache[key], timing = infer(engine, tokenizer, question, context)
        forecast = cache[key]
        start, end = forecast["span_chars"]
        answer = context[start:end] if forecast["margin"] > 0 else ""
        exact, _ = metrics(answer, unit[-1])
        observations[view] = {
            "input": key, "span": [start, end], "margin": forecast["margin"],
            "answer": bool(answer), "normalized": sha(canonical(words(answer))) if words(answer) else None,
            "in_user": bool(answer) and inside_user(context, views[view][dropped:], start, end),
            "exact": exact, "real_call": int(fresh), "inference_wall_ns": round(timing[0] * 1e9),
            "inference_cpu_ns": round(timing[1] * 1e9),
        }
    return {"id": unit[0], "dialogue": unit[1], "stratum": unit[5],
            "known": bool(unit[-1]), "views": observations}


def gates(row):
    latest, long, user = (row["views"][name] for name in VIEWS)
    possible = not latest["answer"] and long["answer"]
    attributed = possible and long["in_user"]
    return possible, attributed, bool(attributed and long["normalized"] and user["answer"]
                                      and user["normalized"] == long["normalized"])


def score(rows):
    eligible = [row for row in rows if gates(row)[0]]
    size = sum(gates(row)[2] for row in eligible)
    ordered = sorted(eligible, key=lambda row: sha("fallback-control-v1|" + row["id"]))
    control = {row["id"] for row in ordered[:size]}
    totals = defaultdict(lambda: defaultdict(Counter))
    pairs = defaultdict(Counter)
    decisions = []
    for row in rows:
        possible, attributed, agreed = gates(row)
        selectors = {"latest": False, "six_turns": True, "unrestricted": possible,
                     "attributed": attributed, "agreement": agreed, "volume_control": row["id"] in control}
        correct = {}
        outputs = {}
        for name, use_long in selectors.items():
            view = "recent" if use_long else "preceding"
            out = row["views"][view]
            correct[name] = out["exact"]
            outputs[name] = view
            for group in ("all", row["stratum"]):
                totals[group][name].update(units=1, exact=int(out["exact"]),
                    incorrect_concrete=int(out["answer"] and not out["exact"]),
                    missed_known=int(row["known"] and not out["answer"]),
                    used_six_turns=int(use_long))
        for name in POLICIES:
            win = correct["agreement"] and not correct[name]
            loss = correct[name] and not correct["agreement"]
            pairs[name].update(wins=int(win), losses=int(loss), ties=int(not (win or loss)))
        decisions.append({"id": row["id"], "view_by_policy": outputs})
    calls = Counter()
    for row in rows:
        for obs in row["views"].values():
            for key in ("real_call", "inference_cpu_ns", "inference_wall_ns"):
                calls[key] += obs[key]
    return {"scope": dict(units=len(rows), dialogues=len({r["dialogue"] for r in rows}),
                          possible=len(eligible), attributed=sum(gates(r)[1] for r in eligible),
                          agreement=size), "model": dict(calls), "counts": totals,
            "paired_agreement_vs": pairs, "decision_sha256": sha(canonical(decisions))}, decisions


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write_json(path, content):
    with path.open("x") as output:
        output.write(json.dumps(content, sort_keys=True, indent=2) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("run", "replay"))
    p.add_argument("out", type=Path)
    p.add_argument("--source", type=Path, default=ROOT / "dialogue-confirmations/cache")
    p.add_argument("--model", type=Path, default=ROOT / "answerability/input")
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    path = args.out / "rows.jsonl"
    start, tick = utc(), time.monotonic()
    frame = Frame(args.source, "train")
    cohort = sample(frame)
    engine, tokenizer = model(args.model)
    if args.command == "run":
        cache = {}
        with path.open("x") as sink:
            for unit in cohort:
                row = predict(unit, frame, engine, tokenizer, cache)
                sink.write(canonical(row) + "\n")
                sink.flush()
        report, decisions = score(read_rows(path))
        write_json(args.out / "summary.json", report)
        with (args.out / "decisions.jsonl").open("x") as sink:
            sink.writelines(canonical(row) + "\n" for row in decisions)
        write_json(args.out / "timing.json", {"start_utc": start, "end_utc": utc(),
                                               "elapsed_with_setup": time.monotonic() - tick})
        return
    rows = read_rows(path)
    if [r["id"] for r in rows] != [u[0] for u in cohort]:
        raise ValueError("Cohort differs")
    report, decisions = score(rows)
    if report != json.loads((args.out / "summary.json").read_text()) or decisions != read_rows(args.out / "decisions.jsonl"):
        raise ValueError("Replayed decisions or totals differ")
    index = {row["id"]: row for row in rows}
    verified = []
    calls = 0
    for s in STRATA:
        units = [u for u in cohort if u[5] == s]
        if not units:
            continue
        unit = min(units, key=lambda u: sha("fallback-replay-v1|" + u[0]))
        rep = predict(unit, frame, engine, tokenizer, {})
        for name, observation in rep["views"].items():
            original = index[unit[0]]["views"][name]
            calls += observation["real_call"]
            for key in ("input", "span", "margin", "normalized", "in_user", "answer", "exact"):
                if original[key] != observation[key]:
                    raise ValueError(f"Different replay for {unit[0]}: {name}/{key}")
        verified.append(unit[0])
    write_json(args.out / "replay.json", {"start_utc": start, "end_utc": utc(), "cases": verified,
        "regenerated_views": len(verified) * len(VIEWS), "real_calls": calls,
        "rescored_units": len(rows), "decision_sha256": report["decision_sha256"]})


if __name__ == "__main__":
    main()
