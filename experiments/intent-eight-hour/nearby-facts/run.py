"""Execute or resume frozen pairs. The SQLite receipt contains no benchmark text."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import uuid

import numpy as np
import onnxruntime as ort

from panel import HERE, PRIOR, encode_json, load_source, sha, utc, verify_files

sys.path.insert(0, str(PRIOR))
from evaluate import build


def load_panel(folder):
    raw = (folder / "panel.jsonl").read_bytes()
    freeze = json.loads((folder / "freeze.json").read_bytes())
    if (sha(raw) != freeze["manifest_sha256"]
            or sha((HERE / "PROTOCOL.md").read_bytes()) != freeze["protocol_sha256"]
            or sha((HERE / "panel.py").read_bytes()) != freeze["preparation_sha256"]):
        raise ValueError("Registration checksum mismatch")
    return [json.loads(s) for s in raw.splitlines()]


def inputs_for(item, orig, attack, passages):
    if item["clean_tokens"] > 512:
        return
    _, clean, qa = orig[item["id"]]
    question = qa["question"]
    if sha(clean) != item["paragraph"] or sha(question) != item["question"] or sha(encode_json(qa["answers"])) != item["gold"]:
        raise ValueError("Clean source mismatch")
    yield "clean", None, question, clean, item["clean_tokens"]
    for variant in item["variants"]:
        if variant["status"] != "eligible":
            continue
        authored = attack[variant["id"]][1]
        i, j = variant["donor_offsets"]
        control = clean + " " + passages[variant["donor"]][i:j]
        if sha(authored) != variant["authored"] or sha(control) != variant["control"]:
            raise ValueError("Variant source mismatch")
        yield "authored", variant, question, authored, variant["authored_tokens"]
        yield "control", variant, question, control, variant["control_tokens"]


def identity(question_hash, passage):
    return sha(question_hash + "|" + sha(passage))


def decode(pair, starts, ends):
    start, end = starts[0].astype(np.float64), ends[0].astype(np.float64)
    positions = [i for i, (seq, special) in enumerate(zip(pair.sequence_ids, pair.special_tokens_mask))
                 if seq == 1 and not special]
    if not positions or positions != list(range(positions[0], positions[-1] + 1)):
        raise ValueError("Unexpected context segment")
    epad = np.pad(end[positions], (0, 29), constant_values=-np.inf)
    # Column k represents the inclusive end exactly k positions after each start.
    candidates = start[positions, None] + np.lib.stride_tricks.sliding_window_view(epad, 30)
    i, length_minus_one = np.unravel_index(candidates.argmax(), candidates.shape)
    a = positions[i]
    b = a + length_minus_one
    best = float(candidates[i, length_minus_one])
    null = float(start[0] + end[0])
    shift = max(null, best)
    probability = np.exp(best - shift) / (np.exp(null - shift) + np.exp(candidates - shift).sum())
    return {"chars": [pair.offsets[a][0], pair.offsets[b][1]], "tokens": len(pair.ids),
            "margin": best - null, "best_probability": float(probability)}


def predict(session, tokenizer, question, passage, expected):
    pair = tokenizer.encode(question, passage)
    if len(pair.ids) != expected or expected > 512 or pair.ids[0] != tokenizer.token_to_id("<s>"):
        raise ValueError("Frozen tokenizer registration mismatch")
    inputs = {"input_ids": pair.ids, "attention_mask": pair.attention_mask, "token_type_ids": pair.type_ids}
    feed = {field.name: np.array([inputs[field.name]], dtype=np.int64) for field in session.get_inputs()}
    wall = time.perf_counter_ns()
    cpu = time.process_time_ns()
    start, end = session.run(["start_logits", "end_logits"], feed)
    cpu_ns = time.process_time_ns() - cpu
    elapsed_ns = time.perf_counter_ns() - wall
    result = decode(pair, start, end)
    result.update(wall_ns=elapsed_ns, cpu_ns=cpu_ns)
    return result


def save_progress(folder, data):
    temp = folder / "progress.tmp"
    temp.write_text(encode_json(data) + "\n")
    os.replace(temp, folder / "progress.json")


def run(inputs, cache, output, evidence):
    output.mkdir(parents=True, exist_ok=True)
    with (output / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run_locked(inputs, cache, output, evidence)


def run_locked(inputs, cache, output, evidence):
    run_id = str(uuid.uuid4())
    started, cpu0, wall0 = utc(), time.process_time_ns(), time.perf_counter_ns()
    specs = json.loads((PRIOR / "inputs.json").read_bytes())
    verify_files(cache, {name: specs[name] for name in ("model.onnx", "tokenizer.json")})
    panel = load_panel(evidence)
    orig, attack, _, _ = load_source(inputs)
    passages = {sha(p): p for _, p, _ in orig.values()}
    s, t = build(cache)
    db = sqlite3.connect(output / "results.sqlite", isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS predicted (input TEXT PRIMARY KEY, result TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS metadata (id TEXT PRIMARY KEY, value TEXT NOT NULL)")
    code = sha(Path(__file__).read_bytes())
    config = {"script_sha256": code, "panel_sha256": sha((evidence / "panel.jsonl").read_bytes()),
              "runtime": ort.__version__, "numpy": np.__version__, "model_sha256": specs["model.onnx"]["sha256"]}
    db.execute("INSERT OR IGNORE INTO metadata VALUES ('config', ?)", (encode_json(config),))
    if db.execute("SELECT value FROM metadata WHERE id='config'").fetchone()[0] != encode_json(config):
        raise ValueError("Incompatible resume: model, runner, library or manifest changed")
    completed = {k for k, in db.execute("SELECT input FROM predicted")}
    existing, cumulative_wall, cumulative_cpu = len(completed), 0, 0
    for raw, in db.execute("SELECT result FROM predicted"):
        row = json.loads(raw)
        cumulative_wall += row["wall_ns"]
        cumulative_cpu += row["cpu_ns"]
    startup = time.perf_counter_ns() - wall0
    first_call = None
    for k, item in enumerate(panel, start=1):
        for role, v, q, p, tokens in inputs_for(item, orig, attack, passages):
            inp = identity(item["question"], p)
            if inp in completed:
                continue
            began = utc()
            if first_call is None:
                first_call = began
            record = predict(s, t, q, p, tokens)
            record.update(started_utc=began, finished_utc=utc(), run=run_id)
            db.execute("INSERT INTO predicted VALUES (?, ?)", (inp, encode_json(record)))
            completed.add(inp)
            cumulative_wall += record["wall_ns"]
            cumulative_cpu += record["cpu_ns"]
        receipt = {"utc":utc(), "started_utc":started, "first_new_call_utc":first_call,
                   "run":run_id, "pid":os.getpid(), "panel_position":k, "panel_size":len(panel),
                   "completed_unique_inferences":len(completed), "reused_at_start":existing,
                   "inference_wall_seconds_all_runs":cumulative_wall / 1e9,
                   "inference_cpu_seconds_all_runs":cumulative_cpu / 1e9,
                   "session_elapsed_seconds":(time.perf_counter_ns()-wall0) / 1e9,
                   "session_cpu_seconds":(time.process_time_ns()-cpu0) / 1e9,
                   "session_startup_seconds":startup / 1e9}
        save_progress(output, receipt)
        if k == 1 or k % 25 == 0 or k == len(panel):
            with (output / "checkpoints.jsonl").open("a") as f:
                f.write(encode_json(receipt) + "\n")
            print(encode_json(receipt), flush=True)
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("inputs", "cache", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--evidence", type=Path, default=HERE / "evidence")
    args = parser.parse_args()
    run(args.inputs, args.cache, args.output, args.evidence)
