"""Run new source-verified QA views and export nontext model receipts."""
import argparse
from contextlib import closing
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import uuid

import onnxruntime
import tokenizers

from panel import canonical, load_sources, panel_rows, sha
from policy import input_key, view_texts

HERE = Path(__file__).resolve().parent
READER = HERE.parent / "answerability"
sys.path.insert(0, str(READER))
from evaluate import build, infer

SEALED = "3ad9b8ebdb79984b20e339c7b52d2845b64384ae"
POLICY_HASH = "8213c74f819c500f4d4bc4f2b98860f4d153988381c86b3dc882271c309a83c1"
PROTOCOL_HASH = "fd23fb500747789e598f6a7bb9dbfadc7cfd3efa95d1f0fb956b1f8331afd05d"


def utc():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_registration(evidence):
    meta = json.loads((evidence / "freeze.json").read_bytes())
    checks = [(HERE/"policy.py", POLICY_HASH), (HERE/"PROTOCOL.md", PROTOCOL_HASH),
              (HERE/"panel.py", meta["panel_code_sha256"]), (evidence/"panel.jsonl", meta["manifest_sha256"])]
    if any(file_sha(file) != expected for file, expected in checks):
        raise ValueError("Registered inputs or policy code changed")
    return meta


def put_file(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"Refusing to replace unrelated evidence: {path}")
    else:
        tmp = path.with_suffix(path.suffix+".pending")
        tmp.write_bytes(raw)
        tmp.replace(path)


def export(db, expected, evidence, journal, config):
    rows = [{"input":key, **json.loads(raw)} for key, raw in db.execute("SELECT key,result FROM predictions ORDER BY rowid")]
    if len(rows) != expected:
        raise ValueError("Cannot export incomplete inference")
    raw = b"".join((canonical(r)+"\n").encode() for r in rows)
    put_file(evidence/"predictions.jsonl", raw)
    timing = {"unique_calls":len(rows), "wall_seconds":sum(r["wall_seconds"] for r in rows),
              "cpu_seconds":sum(r["cpu_seconds"] for r in rows), "first_call_utc":rows[0]["start_utc"],
              "last_call_end_utc":rows[-1]["end_utc"], "predictions_sha256":sha(raw), "configuration":config}
    put_file(evidence/"timing.json", (json.dumps(timing, indent=2, sort_keys=True)+"\n").encode())
    put_file(evidence/"checkpoints.jsonl", (journal/"checkpoints.jsonl").read_bytes())
    print(canonical(timing),flush=True)


def execute(args, db):
    process_wall, process_cpu = time.perf_counter(), time.process_time()
    started = utc()
    freeze = verify_registration(args.evidence)
    specs = json.loads((READER/"inputs.json").read_bytes())
    for name in ("model.onnx","tokenizer.json"):
        if file_sha(args.cache/name) != specs[name]["sha256"]:
            raise ValueError(f"Reader checksum disagrees: {name}")
    config = {"seal":SEALED,"panel_sha256":freeze["manifest_sha256"],"policy_sha256":POLICY_HASH,
              "reader_code_sha256":file_sha(READER/"evaluate.py"),"weights_sha256":specs["model.onnx"]["sha256"],
              "tokenizer_sha256":specs["tokenizer.json"]["sha256"],"runner_sha256":file_sha(Path(__file__)),
              "onnxruntime":onnxruntime.__version__,"tokenizers":tokenizers.__version__}
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS predictions(key TEXT PRIMARY KEY, result TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS configuration(id TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("INSERT OR IGNORE INTO configuration VALUES ('registered',?)",(canonical(config),))
    if db.execute("SELECT value FROM configuration WHERE id='registered'").fetchone()[0] != canonical(config):
        raise ValueError("Resume identity disagrees with recorded run")
    session_id = str(uuid.uuid4())
    done = set()
    infer_wall, infer_cpu = 0.,0.
    for k, raw in db.execute("SELECT key,result FROM predictions"):
        item = json.loads(raw)
        done.add(k)
        infer_wall += item["wall_seconds"]
        infer_cpu += item["cpu_seconds"]
    initial = len(done)
    if initial == freeze["unique_eligible_inference_inputs"]:
        export(db, initial, args.evidence, args.output, config)
        return
    source = load_sources(args.inputs)
    session, tokenizer = build(args.cache)
    manifest = (args.evidence/"panel.jsonl").read_text().splitlines()
    startup = time.perf_counter() - process_wall
    first_new_call = None
    seen = set()
    for index,(row,examples) in enumerate(panel_rows(source,tokenizer)):
        if canonical(row) != manifest[index]:
            raise ValueError(f"Source/manifest disagreement at row {index}")
        for ex in examples:
            d = row["populations"][ex["population"]]["arms"][ex["arm"]]
            # The model receives the question and one unlabelled passage at a time.
            descriptors = [d["a"],d["b"],*d["local"]]
            texts = view_texts(ex["units"])
            if len(texts) != len(descriptors):
                raise ValueError("Descriptor count disagrees")
            for text,expected in zip(texts, descriptors):
                question = ex["question"]
                key = input_key(question, text)
                if key != expected["input"]:
                    raise ValueError("Input identity disagrees")
                seen.add(key)
                if key in done:
                    continue
                began = utc()
                if first_new_call is None:
                    first_new_call = began
                prediction,(wall,cpu) = infer(session,tokenizer,question,text)
                if prediction["tokens"] != expected["tokens"]:
                    raise ValueError("Unexpected model input length")
                result = {"chars":prediction["span_chars"],"margin":prediction["margin"],"tokens":prediction["tokens"],
                          "wall_seconds":wall,"cpu_seconds":cpu,"start_utc":began,"end_utc":utc(),"run":session_id}
                db.execute("INSERT INTO predictions VALUES (?,?)",(key,canonical(result)))
                done.add(key)
                infer_wall += wall
                infer_cpu += cpu
        receipt = {"utc":utc(),"run":session_id,"pid":os.getpid(),"started_utc":started,"first_new_utc":first_new_call,
                   "root_position":index+1,"roots":len(manifest),"unique_completed":len(done),"reused_at_start":initial,
                   "expected":freeze["unique_eligible_inference_inputs"],"session_elapsed_seconds":time.perf_counter()-process_wall,
                   "session_cpu_seconds":time.process_time()-process_cpu,"session_startup_seconds":startup,
                   "inference_wall_seconds_all_runs":infer_wall,"inference_cpu_seconds_all_runs":infer_cpu}
        pending = args.output/"progress.pending"
        pending.write_text(canonical(receipt)+"\n")
        pending.replace(args.output/"progress.json")
        if index == 0 or (index+1)%25 == 0 or index+1 == len(manifest):
            with (args.output/"checkpoints.jsonl").open("a") as f:
                f.write(canonical(receipt)+"\n")
            print(canonical(receipt),flush=True)
    if seen != done or len(done) != freeze["unique_eligible_inference_inputs"]:
        raise ValueError("Incomplete or additional model inputs")
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    export(db, len(done), args.evidence, args.output, config)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","cache","output"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--evidence", default=HERE/"evidence", type=Path)
    opts = p.parse_args()
    opts.output.mkdir(parents=True,exist_ok=True)
    with (opts.output/"worker.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with closing(sqlite3.connect(opts.output/"inference.sqlite",isolation_level=None)) as connection:
            execute(opts,connection)
