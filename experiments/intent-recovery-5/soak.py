"""Reproducible paired-record experiment. Compare all eligible renderers, preserving failure seeds."""
import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import time

from experiment import RECORD_ARMS, SOURCE_ARMS, render
from fixtures.reader_cases import TASKS, TEAMS

PAIR_TYPES = ("named", "paraphrased", "retired_alias", "quote_scope", "source_only")
SUBJECTS = (("headset", "audio receiver"), ("credential", "entry pass"), ("barge", "cargo boat"),
            ("placard", "display sign"), ("kiln", "firing oven"), ("sconce", "wall lamp"),
            ("lift", "elevator"), ("courier", "messenger"), ("canopy", "awning"))
UTC = timezone.utc
START_SEED = 2026120100


def row(i, text, quote, status="commitment", scope=""):
    return dict(id=f"I{i}", status=status, text=text, quote=quote, scope=scope)


def make_pair(seed):
    rng = random.Random(seed)
    mode = PAIR_TYPES[(seed-START_SEED) % len(PAIR_TYPES)]
    subject, alias = rng.choice(SUBJECTS)
    size = rng.choice((9, 29, 52, 81))
    pos = rng.randrange(1, size-1)
    cap = rng.choice((350, 800, 1500))
    area = rng.choice(("Hill", "East", "Vine", "West", "Delta"))
    other = rng.choice(("stage", "warehouse", "office", "orchard"))
    values = rng.sample(range(10000,100000), 3)
    left, right, retired = [f"V{n}" for n in values]
    question = f"Which reference did we settle on for the {area} {subject}?"
    if mode == "paraphrased":
        question = f"What identifier should be used for the {alias}?"
    elif mode == "retired_alias":
        question = f"For the project once called {area} {alias}, what is the current reference?"
    items = []
    turns = []
    for i in range(size):
        text = f"{rng.choice(TASKS)} the {rng.choice(TEAMS)}."
        if i % 5 == 1:
            text = f"Use reference D{rng.randrange(10000,100000)} for the {other} {subject}."
        items.append(row(i, text, text, rng.choice(("commitment","preference","deferred","authorized","draft")), other))
        turns.append({"role":"user","content":text + " Please keep that instruction for the project handoff."})
    records, dialogs = [], []
    for value, opposite in ((left,right),(right,left)):
        changes = list(items)
        chat = list(turns)
        label = "map-room project" if mode == "retired_alias" else f"{area} {subject}"
        text = f"Current reference for the {label}."
        quote = f"The reference approved for the {label} is {value}, for this trial only."
        scope = "trial only"
        if mode == "named":
            text += f" Use {value}."
        if mode == "quote_scope":
            text = f"Use the new {subject} reference at every site."
        target = row(pos,text,quote,scope=scope)
        if mode == "retired_alias":
            old = row(pos-1,f"Former {area} {alias}",f"Use the previous reference {retired} for the {area} {alias}.")
            changes[pos-1] = old
            target["replaces"] = [old["id"]]
        if mode == "source_only":
            target = row(pos, text, "The new reference will be in the handoff.", "uncertain", area)
            chat[pos:pos+1] = [{"role":"assistant","content":f"I propose {opposite} for the {area} {subject}."},
                               {"role":"user","content":f"For the {area} {subject}, use {value} instead."}]
        else:
            chat[pos] = {"role":"user","content":quote}
        changes[pos] = target
        records.append(dict(version=1,objective=dict(text="Prepare the work plan",quote="Maintain our decisions."), items=changes, checks=[]))
        dialogs.append(chat)
    return mode, cap, question, records, dialogs, (left, right)


def one_seed(seed, counts, errors):
    mode, cap, q, records, chats, keys = make_pair(seed)
    arms = SOURCE_ARMS if mode == "source_only" else RECORD_ARMS
    for arm in arms:
        report = counts.setdefault(f"{mode}/{arm}", Counter())
        report["pairs"] += 1
        try:
            outs = []
            begin = time.perf_counter_ns()
            for i in range(2):
                # Isolate each renderer and detect mutation. Author-provided functions are never given the scoring keys.
                rec, turns = copy.deepcopy((records[i],chats[i]))
                out = render(arm,rec,q,turns,cap)
                if not isinstance(out,str) or len(out)>cap: raise ValueError("character contract")
                if rec!=records[i] or turns!=chats[i]: raise ValueError("input mutation")
                outs.append(out)
            report["pair_time_ns"] += time.perf_counter_ns()-begin
            same = outs[0] == outs[1]
            if mode == "source_only" and arm in ("baseline","capture_record") and not same:
                raise ValueError("record-only output changed on identical inputs")
            report["identical"] += same
            report["distinguished_with_values"] += (not same and all(k in s for k,s in zip(keys,outs)))
            report["passed"] += 1
        except Exception as exc:
            report["errors"] += 1
            errors.append(dict(seed=seed, arm=arm, reason=f"{type(exc).__name__}: {exc}"[:500]))


def batch(first, count):
    start = datetime.now(UTC).isoformat()
    wall = time.monotonic()
    cpu = time.process_time()
    counts, errors = {}, []
    for seed in range(first,first+count):
        one_seed(seed,counts,errors)
    elapsed = time.monotonic()-wall
    used = time.process_time()-cpu
    return dict(first=first,count=count,start=start,end=datetime.now(UTC).isoformat(),
                seconds=elapsed,cpu_seconds=used,credited_seconds=min(elapsed,2*used),
                metrics=counts,errors=errors)


def code_digest():
    paths = [Path(__file__),Path(__file__).with_name("experiment.py"),
             Path(__file__).parent/"fixtures"/"reader_cases.py"]
    paths.extend(sorted((Path(__file__).parent/"candidates").glob("*.py")))
    h=hashlib.sha256()
    for p in paths: h.update(p.name.encode()+b"\0"+p.read_bytes()+b"\0")
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",type=int,default=START_SEED)
    p.add_argument("--count",type=int,default=24,help="cases per batch")
    p.add_argument("--hours",type=float,default=0,help="target cumulative measured hours; 0 runs one batch")
    p.add_argument("--log",type=Path,help="append-only JSONL; resume an existing continuous run")
    args=p.parse_args()
    if args.count<1 or args.hours<0: p.error("count must be positive and hours nonnegative")
    if args.hours and not args.log: p.error("--hours requires --log")
    if not args.log:
        print(json.dumps(batch(args.seed,args.count),sort_keys=True)); return
    import fcntl, os
    digest=code_digest()
    with args.log.open("a+") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        f.seek(0)
        first=args.seed; elapsed=0
        for line in f:
            event=json.loads(line)
            if event["digest"]!=digest or event["first"]!=first:
                raise RuntimeError("incompatible source or non-contiguous checkpoint")
            first+=event["count"]; elapsed+=event["credited_seconds"]
        while not args.hours or elapsed<args.hours*3600:
            event=batch(first,args.count)
            event["digest"]=digest
            f.write(json.dumps(event,sort_keys=True)+"\n");f.flush();os.fsync(f.fileno())
            elapsed+=event["credited_seconds"];first+=event["count"]
            if not args.hours:break


if __name__ == "__main__":
    main()
