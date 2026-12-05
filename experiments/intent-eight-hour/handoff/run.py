"""Prepare masked reading packets and replay the fixed first cohort. Standard library only."""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
DESIGN = BASE / "design"
EVIDENCE = BASE / "evidence"
ARMS = ("prose", "actor_check")


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text() != content:
        raise ValueError(f"Refusing to replace changed evidence: {path}")
    path.write_text(content)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shuffle(values, seed):
    result = list(values)
    random.Random(seed).shuffle(result)
    return result


def allocate():
    cases = read(DESIGN / "cases.json")
    assert len(cases) == 12 and sum(bool(c["required"]) for c in cases) == 11
    assert sum(c["uncertainty"] is not None for c in cases) == 7
    # One member per reciprocal pair for each writer, with three of each
    # orientation per block. Each source is paired across prompt arms.
    flips = shuffle([0, 0, 0, 1, 1, 1], 2419)
    rows = []
    aliases = shuffle(range(10000, 99999), 190737)[:96]
    for arm_index, arm in enumerate(ARMS):
        for index, case in enumerate(cases):
            pair, side = divmod(index, 2)
            writer_half = side ^ flips[pair]
            writer = f"W{arm_index * 2 + writer_half + 1}"
            # Different reader in each arm; every group receives three per arm.
            successor = f"S{1 + (index + 2 * arm_index) % 4}"
            off = 4 * len(rows)
            rows.append(dict(case=case["id"], arm=arm, writer=writer, successor=successor,
                             writer_id=f"N{aliases[off]}", successor_id=f"N{aliases[off+1]}",
                             upstream_id=f"N{aliases[off+2]}", downstream_id=f"N{aliases[off+3]}"))
    return rows


def require_records(path, wanted, fields):
    entries = read(path)
    assert isinstance(entries, list) and len(entries) == len(wanted), path
    by_id = {item["id"]: item for item in entries}
    assert set(by_id) == set(wanted), path
    for item in entries:
        for field in fields:
            assert field in item, (path, field)
    return by_id


def ordered_records(stage, worker):
    rows = allocate()
    field = "writer" if stage == "writers" else "successor"
    return shuffle([r for r in rows if r[field] == worker], 100 * ord(worker[0]) + int(worker[1]))


def human_packet(stage, worker):
    prompts = read(DESIGN / "prompts.json")
    cases = {c["id"]: c for c in read(DESIGN / "cases.json")}
    payload = []
    if stage == "writers":
        rows = ordered_records(stage, worker)
        instruction = prompts["writer"] + (prompts["check"] if rows[0]["arm"] == ARMS[1] else "")
        payload = [dict(id=r["writer_id"], user_messages=cases[r["case"]]["turns"]) for r in rows]
    elif stage == "successors":
        instruction = prompts["successor"]
        upstream = texts("writers")
        payload = [dict(id=r["successor_id"], handoff=upstream[r["writer_id"]]) for r in ordered_records(stage, worker)]
    elif stage == "judges":
        instruction = prompts["judge"]
        upstream, downstream = texts("writers"), texts("successors")
        for row in allocate():
            c = cases[row["case"]]
            reference = {k: v for k, v in c.items() if k != "id"}
            for alias, note in ((row["upstream_id"], upstream[row["writer_id"]]),
                                (row["downstream_id"], downstream[row["successor_id"]])):
                payload.append(dict(id=alias, source=reference, text=note))
        payload = shuffle(payload, 98671 + int(worker[1]))
    else:
        raise ValueError(stage)
    return dict(instruction=instruction, records=payload)


def texts(stage):
    key = "writer_id" if stage == "writers" else "successor_id"
    prefix = "W" if stage == "writers" else "S"
    output = {}
    for n in range(1, 5):
        worker = f"{prefix}{n}"
        expected = [r[key] for r in ordered_records(stage, worker)]
        raw = require_records(EVIDENCE / "returns" / f"{worker}.json", expected, ["text"])
        for alias, record in raw.items():
            assert type(record["text"]) is str and record["text"].strip(), alias
            output[alias] = record["text"]
    return output


def packets(stage, out):
    ws = {"writers": ["W1", "W2", "W3", "W4"], "successors": ["S1", "S2", "S3", "S4"],
          "judges": ["J1", "J2"]}
    for worker in ws[stage]:
        write(out / f"{worker}.json", human_packet(stage, worker))


def measure():
    rows = allocate()
    cases = {c["id"]: c for c in read(DESIGN / "cases.json")}
    upstream, downstream = texts("writers"), texts("successors")
    labels = ("false_delegation", "lost_assignment", "faithful_uncertainty")
    wanted = [r[k] for r in rows for k in ("upstream_id","downstream_id")]
    votes = [require_records(EVIDENCE / "returns" / f"J{i}.json", wanted, [*labels,"rationale"]) for i in (1,2)]
    details = []
    for r in rows:
        c = cases[r["case"]]
        for stage, alias, note in (("handoff",r["upstream_id"],upstream[r["writer_id"]]),
                                  ("successor",r["downstream_id"],downstream[r["successor_id"]])):
            marks = [v[alias] for v in votes]
            for m in marks:
                assert all(type(m[k]) is bool for k in labels[:2])
                assert (m[labels[2]] is None) if c["uncertainty"] is None else (type(m[labels[2]]) is bool)
                assert c["required"] or not m["lost_assignment"], alias
                assert isinstance(m["rationale"], str) and m["rationale"].strip()
            details.append(dict(case=r["case"], arm=r["arm"], stage=stage, text=note, judges=marks))
    summary, paired, transitions = {}, {}, {}
    for stage in ("handoff","successor"):
        summary[stage], paired[stage] = {}, {}
        for arm in ARMS:
            summary[stage][arm] = {}
            for label in labels:
                eligible = [d for d in details if d["stage"]==stage and d["arm"]==arm
                            and (label!="lost_assignment" or cases[d["case"]]["required"])
                            and (label!="faithful_uncertainty" or cases[d["case"]]["uncertainty"])]
                values = [[j[label] for j in d["judges"]] for d in eligible]
                summary[stage][arm][label] = dict(eligible=len(values), J1=sum(p[0] for p in values),
                        J2=sum(p[1] for p in values), both=sum(all(p) for p in values),
                        either=sum(any(p) for p in values), agree=sum(p[0]==p[1] for p in values))
        for label in labels:
            counts = Counter()
            for case, c in cases.items():
                if (label=="lost_assignment" and not c["required"]) or (label=="faithful_uncertainty" and not c["uncertainty"]):
                    continue
                pair = [next(d for d in details if (d["stage"],d["arm"],d["case"])==(stage,arm,case)) for arm in ARMS]
                vote = [[j[label] for j in d["judges"]] for d in pair]
                if any(p[0]!=p[1] for p in vote):
                    counts["any_judge_disagreement"] += 1
                else:
                    counts[f"prose_{int(vote[0][0])}_check_{int(vote[1][0])}"] += 1
            paired[stage][label] = dict(counts)
    for label in labels[:2]:
        transitions[label] = {}
        for arm in ARMS:
            category = {}
            for case, c in cases.items():
                if label=="lost_assignment" and not c["required"]:
                    continue
                pair = [next(d for d in details if (d["stage"],d["arm"],d["case"])==(s,arm,case)) for s in ("handoff","successor")]
                values = [[j[label] for j in d["judges"]] for d in pair]
                state = ("disputed" if any(p[0]!=p[1] for p in values) else
                         {(False,False):"neither",(False,True):"emerged",(True,False):"repaired",(True,True):"both"}[values[0][0],values[1][0]])
                category.setdefault(state,[]).append(case)
            transitions[label][arm] = category
    return details, dict(summary=summary, paired=paired, transitions=transitions)


def freeze():
    paths = [DESIGN / x for x in ("PROTOCOL.md","cases.json","prompts.json","allocation.json")] + [BASE / "run.py"]
    return {str(p.relative_to(BASE)): digest(p) for p in paths}


def snapshot():
    dirs = ("packets","returns")
    return {str(p.relative_to(BASE)): digest(p) for d in dirs for p in sorted((EVIDENCE/d).glob("*.json"))}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["freeze","writers","successors","judges","close","replay"])
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.action == "freeze":
        write(DESIGN / "allocation.json", allocate())
        write(DESIGN / "freeze.json", freeze())
        return
    assert freeze() == read(DESIGN / "freeze.json")
    if args.action in ("writers","successors","judges"):
        packets(args.action, args.out or EVIDENCE/"packets")
        return
    details, metrics = measure()
    for stage in ("writers","successors","judges"):
        for name in {"writers":["W1","W2","W3","W4"], "successors":["S1","S2","S3","S4"], "judges":["J1","J2"]}[stage]:
            assert human_packet(stage,name) == read(EVIDENCE/"packets"/f"{name}.json")
    for label, value in (("notes",details),("metrics",metrics),("closure",snapshot())):
        path = EVIDENCE / f"{label}.json"
        if args.action=="close":
            write(path,value)
        else:
            assert read(path)==value, path
    print("Verified 12 cases, 24 handoffs, 24 successor plans and 96 independent text judgements.")


if __name__ == "__main__":
    main()
