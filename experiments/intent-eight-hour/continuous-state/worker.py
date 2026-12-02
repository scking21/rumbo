"""Continuously process fresh matched dialogue-state cases until the campaign close."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import uuid

from frame import Frame, HERE, canonical, metrics, sha
from restore import restore

sys.path.insert(0, str(HERE.parent / "answerability"))
from evaluate import infer
from tokenizers import Tokenizer
import onnxruntime as ort

ROOT = Path("/workspace/scratch/rumbo-eight-hour")
STOP = datetime.fromisoformat("2026-12-02T17:48:45+00:00").timestamp()


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def write(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(canonical(obj) + "\n")
    temp.replace(path)


def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.execute("pragma journal_mode=WAL")
    db.execute("pragma synchronous=FULL")
    db.executescript("""
        create table if not exists jobs(i integer primary key,id text not null unique,body text not null,chain text not null);
        create table if not exists cache(hash text primary key,forecast text not null);
        create table if not exists meta(k text primary key,v text not null);
        create table if not exists sessions(id text primary key, opened text, ended text, reason text);
    """)
    return db


def model(cache):
    manifest = json.loads((HERE.parent / "answerability/inputs.json").read_bytes())
    for name in ("model.onnx", "tokenizer.json"):
        with (cache / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != manifest[name]["sha256"]:
                raise ValueError("Model or tokenizer does not match the registered input")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return (ort.InferenceSession(str(cache / "model.onnx"), opts, providers=["CPUExecutionProvider"]),
            Tokenizer.from_file(str(cache / "tokenizer.json")))


def passage(question, turns, tokenizer):
    dropped = 0
    for start in range(len(turns)):
        block = "\n".join(f"{role.title()}: {text}" for role, text in turns[start:])
        if len(tokenizer.encode(question, block).ids) <= 512:
            return block, dropped
        dropped += 1
    raise ValueError("Single last utterance exceeds 512 tokens; cannot truncate it under the protocol")


def observation(session, tok, db, question, turns, aliases):
    context, dropped = passage(question, turns, tok)
    key = sha(canonical([question, context]))
    existing = db.execute("select forecast from cache where hash=?", (key,)).fetchone()
    wall_ns = cpu_ns = 0
    if existing is None:
        prediction, timing = infer(session, tok, question, context)
        wall_ns, cpu_ns = (round(s * 1e9) for s in timing)
        db.execute("insert into cache values(?,?)", (key, canonical(prediction)))
    else:
        prediction = json.loads(existing[0])
    start, end = prediction["span_chars"]
    answer = context[start:end] if prediction["margin"] > 0 else ""
    exact, f1 = metrics(answer, aliases)
    return {"input": key, "span": [start, end], "dropped_turns": dropped, "margin": prediction["margin"],
            "num_calls": int(existing is None), "answered": bool(answer), "exact": exact, "f1": f1,
            "wall_ns": wall_ns, "cpu_ns": cpu_ns}


def read_progress(db):
    saved = db.execute("select v from meta where k='progress'").fetchone()
    if saved:
        out = json.loads(saved[0])
        last = db.execute("select i,chain from jobs order by i desc limit 1").fetchone()
        if last != (out["completed_units"] - 1, out["chain"]):
            raise ValueError("Unexpected last committed index or chain")
        return out
    if db.execute("select count(*) from jobs").fetchone()[0]:
        raise ValueError("Missing progress for nonempty journal")
    return {"completed_units": 0, "real_calls": 0, "working_wall_ns": 0, "inference_wall_ns": 0,
            "inference_cpu_ns": 0, "active_start_utc": None, "last_utc": None, "chain": "0"*64}


def run(args):
    args.state.mkdir(parents=True, exist_ok=True)
    with (args.state / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if time.time() >= STOP:
            return
        db = connect(args.state / "state.sqlite")
        progress = read_progress(db)
        if args.state.resolve() == (ROOT / "continuous-state").resolve() or args.restore_public:
            recovered = restore(db, HERE / "checkpoints", progress)
            if recovered:
                write(args.state / "recovered.json", {"readback_utc":utc(),"archived_rows_restored":recovered,
                      "resume_after":progress["last_utc"],"chain":progress["chain"]})
        rid, opened = uuid.uuid4().hex, utc()
        with db:
            db.execute("insert into sessions values(?,?,null,null)", (rid, opened))
        write(args.state / "owner.json", {"pid": os.getpid(), "run":rid, "opened":opened, "prior":progress["last_utc"]})
        detector, tok = model(args.model)
        offset = 0
        reason = "queue_exhausted"
        for phase in ("test", "train"):
            if time.time() >= STOP:
                reason = "campaign_cutoff"
                break
            frame = Frame(args.source, phase)
            manifest = {"phase":phase, "size": len(frame.units), "strata":frame.counts,
                        "order_sha256":sha("\n".join(u[0] for u in frame.units))}
            write(args.state / f"frame-{phase}.json", manifest)
            prior = db.execute("select v from meta where k=?", ("frame:"+phase,)).fetchone()
            if prior and json.loads(prior[0]) != manifest:
                raise ValueError("Resumed frame order differs")
            with db:
                db.execute("insert or ignore into meta values(?,?)", ("frame:"+phase,canonical(manifest)))
            first = max(0, progress["completed_units"] - offset)
            for pos in range(first, len(frame.units)):
                if time.time() >= STOP:
                    reason = "campaign_cutoff"
                    break
                if args.max_new is not None and progress["completed_units"] >= args.max_new:
                    reason = "limited_verification_run"
                    break
                unit = frame.units[pos]
                uid, did, _, _, _, k, old, new = unit
                start, tick = utc(), time.perf_counter_ns()
                question, views = frame.build(unit)
                with db:
                    conditions = {key: observation(detector, tok, db, question, turns, new) for key, turns in views.items()}
                    end, work = utc(), time.perf_counter_ns() - tick
                    baseline = bool(set(old) & set(new)) if old and new else (not old and not new)
                    body = canonical({"unit_id":uid,"dialogue":did,"phase":phase,"stratum":k,"run":rid,
                                    "start_utc":start,"end_utc":end,"work_ns":work,"carry_exact":baseline,
                                    "settled":bool(new),"conditions":conditions})
                    chain = hashlib.sha256(bytes.fromhex(progress["chain"]) + body.encode()).hexdigest()
                    i = offset + pos
                    if i != progress["completed_units"]:
                        raise ValueError("Noncontiguous next index")
                    db.execute("insert into jobs values(?,?,?,?)",(i, uid, body, chain))
                    progress["chain"] = chain
                    progress["completed_units"] += 1
                    progress["real_calls"] += sum(v["num_calls"] for v in conditions.values())
                    progress["working_wall_ns"] += work
                    progress["inference_wall_ns"] += sum(v["wall_ns"] for v in conditions.values())
                    progress["inference_cpu_ns"] += sum(v["cpu_ns"] for v in conditions.values())
                    progress["last_utc"] = end
                    progress["active_start_utc"] = progress["active_start_utc"] or start
                    progress.update({"pid":os.getpid(),"run":rid,"phase":phase})
                    db.execute("insert or replace into meta values('progress',?)",(canonical(progress),))
                write(args.state / "progress.json", progress)
            else:
                offset += len(frame.units)
                continue
            break
        with db:
            db.execute("update sessions set ended=?,reason=? where id=?", (utc(),reason,rid))
        write(args.state / "stopped.json", {"run":rid,"reason":reason,"time":utc(),"progress":progress})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--state", type=Path, default=ROOT / "continuous-state")
    parser.add_argument("--source", type=Path, default=ROOT / "dialogue-confirmations/cache")
    parser.add_argument("--model", type=Path, default=ROOT / "answerability/input")
    parser.add_argument("--restore-public", action="store_true", help="Also restore archives when using an isolated replay state.")
    parser.add_argument("--max-new", type=int, help="For isolated replay, stop at this absolute row count.")
    run(parser.parse_args())
