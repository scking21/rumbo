"""Verify the chronological ledgers and independently regenerate one full batch per lane."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from campaign import BASE, ZERO, encode, estimate, load_lane, read


def ledger(directory, filename):
    raw = directory / filename
    path = raw if raw.exists() else raw.with_suffix(raw.suffix + ".gz")
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def check(value, issue):
    if not value:
        raise ValueError(issue)


def collect(folder, complete=True):
    cfg = read(folder / "config.json")
    names = cfg["lanes"]
    gate = read(folder / "start.json")
    result = {}
    if complete:
        check(read(folder / "finished.json")["status"] == "complete", "Unfinished attempt")
    for name in names:
        slot = folder / name
        rows = ledger(slot, "batches.jsonl")
        check(rows, f"No finished batch for {name}")
        first_expected = cfg["attempt"] * 10**14 + int(name.split("_",1)[0]) * 10**11
        next_seed, prev, prev_end = first_expected, ZERO, None
        total_credited, total_cpu, biggest_gap = 0, 0, 0
        sketch = [0] * 256
        groups = {}
        for i, row in enumerate(rows):
            check(row["lane"] == name and row["batch"] == i and row["first_seed"] == next_seed, "Batch/seed discontinuity")
            claimed = row["chain"]
            unsigned = {key: val for key,val in row.items() if key != "chain"}
            check(row["previous"] == prev and hashlib.sha256(encode(unsigned)).hexdigest() == claimed, "Digest chain mismatch")
            gap = (row["begin_ns"] - prev_end) if prev_end is not None else row["begin_ns"] - gate["monotonic_ns"]
            check(0 <= gap <= cfg["max_gap"] * 1e9, "Gap between recorded batches")
            check(0 < row["max_observation_gap_ns"] <= cfg["max_gap"] * 1e9, "Observation discontinuity")
            check(0 < row["credited_ns"] <= row["end_ns"] - row["begin_ns"], "Inflated credited time")
            check(row["cpu_ns"] > 0 and row["trials"] > 0, "Empty batch")
            check(sum(sum(c) for c in row["slices"].values()) == row["trials"], "Slice counts don't sum to trials")
            if prev_end is not None:
                check(gap == row["checkpoint_gap_ns"], "Mismatch between timestamps and archived checkpoint overhead")
            total_credited += row["credited_ns"]
            total_cpu += row["cpu_ns"]
            biggest_gap = max(biggest_gap, gap, row["max_observation_gap_ns"])
            check(row["total_credited_ns"] == total_credited, "Credited time ledger mismatch")
            for family, values in row["slices"].items():
                check(len(values) == 4 and min(values) >= 0, "Invalid paired outcome counts")
                c = groups.setdefault(family, [0]*4)
                for j,x in enumerate(values):
                    c[j] += x
            regs = bytes.fromhex(row["public_hll"])
            check(len(regs) == 256 and max(regs) <= 57, "Invalid diversity sketch")
            sketch = [max(x,y) for x,y in zip(sketch,regs)]
            next_seed += row["trials"]
            prev, prev_end = claimed, row["end_ns"]
        if complete:
            final = read(slot / "done.json")
            check(final == {"batches":len(rows),"next_seed":next_seed,"credited_ns":total_credited,"last_chain":prev}, "Closing receipt differs")
        paired = [sum(v[i] for v in groups.values()) for i in range(4)]
        which = int.from_bytes(hashlib.sha256(("rumbo-verify-v1/"+name).encode()).digest()[:8],"big") % len(rows)
        result[name] = {"batches":len(rows),"trials":next_seed-first_expected,"first_seed":first_expected,"next_seed":next_seed,
                        "first_begin_ns":rows[0]["begin_ns"],"last_end_ns":rows[-1]["end_ns"],
                        "first_utc":rows[0]["begin_utc"],"last_utc":rows[-1]["end_utc"],"credited_ns":total_credited,
                        "cpu_ns":total_cpu,"max_observed_gap_ns":biggest_gap,"chain":prev,"estimate_public_inputs":estimate(sketch),
                        "both_correct":paired[0],"baseline_only":paired[1],"candidate_only":paired[2],"both_wrong":paired[3],
                        "baseline_correct":paired[0]+paired[1],"candidate_correct":paired[0]+paired[2],"slices":groups,
                        "replay_batch":which}
    starts=[row["first_begin_ns"] for row in result.values()]
    ends=[row["last_end_ns"] for row in result.values()]
    shared=min(ends)-max(starts)
    minimum=min(r["credited_ns"] for r in result.values())
    if complete:
        check(min(shared,minimum) >= cfg["seconds"]*1e9, "One or more duration requirements were missed")
    return {"attempt":cfg["attempt"],"source_commit":cfg["commit"],"target_seconds":cfg["seconds"],"lanes":result,
            "shared_ns":shared,"minimum_credited_ns":minimum,"total_cpu_ns":sum(r["cpu_ns"] for r in result.values()),
            "trials":sum(r["trials"] for r in result.values()),"batches":sum(r["batches"] for r in result.values())}


def replay(folder, name):
    rows = ledger(folder / name,"batches.jsonl")
    choice = int.from_bytes(hashlib.sha256(("rumbo-verify-v1/"+name).encode()).digest()[:8],"big") % len(rows)
    batch = rows[choice]
    module = load_lane(name)
    digest = hashlib.sha256()
    counts = {}
    for seed in range(batch["first_seed"], batch["first_seed"]+batch["trials"]):
        row = module.trial(seed)
        digest.update(encode(row)+b"\n")
        pair = [encode(row[policy]) == encode(row["gold"]) for policy in ("baseline","candidate")]
        index = {(True,True):0,(True,False):1,(False,True):2,(False,False):3}[tuple(pair)]
        counts.setdefault(row["slice"],[0]*4)[index] += 1
    check(digest.hexdigest()==batch["result_sha256"] and counts==batch["slices"],f"Full batch replay differs for {name}")
    examples=ledger(folder/name,"examples.jsonl")
    for example in examples:
        check(encode(module.trial(example["seed"])) == encode(example["row"]),f"Archived exemplar differs for {name}")
    return {"lane":name,"batch":choice,"trials":batch["trials"],"examples":len(examples),"sha256":digest.hexdigest()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--live",action="store_true",help="Verify and summarize the observed prefix without requiring three hours.")
    p.add_argument("--replay",action="store_true",help="Regenerate one predetermined complete batch per lane and all published examples.")
    p.add_argument("--one-lane",help=argparse.SUPPRESS)
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    if args.one_lane:
        print(json.dumps(replay(args.folder,args.one_lane)))
        return
    report=collect(args.folder,complete=not args.live)
    if args.replay:
        report["replays"]=[]
        for lane in report["lanes"]:
            run=subprocess.check_output([sys.executable,"-B",__file__,str(args.folder),"--one-lane",lane],text=True,
                                        env={**__import__("os").environ,"PYTHONHASHSEED":"0"})
            report["replays"].append(json.loads(run))
    if args.out:
        args.out.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(f'{len(report["lanes"])} lanes, {report["batches"]} batches, {report["trials"]} paired trials; '
          f'{report["shared_ns"]/1e9:.3f}s overlap, {report["minimum_credited_ns"]/1e9:.3f}s minimum credited. '
          f'{len(report.get("replays",[]))} full batch replays.')


if __name__=="__main__":
    main()
