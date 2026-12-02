"""Run the registered no-answer comparison and re-score its portable output."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import time

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "lookup-evaluation/data"
AUXILIARY = re.compile(r"^(?:am|are|is|was|were|do|does|did|has|have|had|can|could|may|might|should|would|will|must)\b", re.I)
SEED = b"rumbo-answerability-control-v1"


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def control(cache, tokenizer):
    data = json.loads((cache / "dev-v2.0.json").read_bytes())
    eligible = Counter()
    pool = []
    for article in data["data"]:
        for paragraph in article["paragraphs"]:
            context = paragraph["context"]
            paragraph_id = hashlib.sha256(context.encode()).hexdigest()
            for qa in paragraph["qas"]:
                question = qa["question"]
                if len(tokenizer.encode(question, context).ids) > 512:
                    eligible["over_limit"] += 1
                    continue
                supported = not qa["is_impossible"]
                eligible["answerable" if supported else "unanswerable"] += 1
                priority = hashlib.sha256(SEED + qa["id"].encode()).digest()
                pool.append((priority, qa["id"], question, context, paragraph_id, supported))
    selected, seen, count = [], set(), Counter()
    for _, key, question, context, paragraph, label in sorted(pool):
        if paragraph in seen or count[label] == 192:
            continue
        seen.add(paragraph)
        count[label] += 1
        selected.append((key, question, context, paragraph, label))
        if len(selected) == 384:
            break
    return selected, dict(eligible)


def product():
    inputs = lines(DATA / "public/tasks.jsonl")
    labels = {r["id"]: r["expected"] == "report" for r in lines(DATA / "secret/key.jsonl")}
    return [(r["id"], r["question"], r["record_quote"], r["group"], labels[r["id"]]) for r in inputs]


def build(cache):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(cache / "model.onnx"), opts, providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(str(cache / "tokenizer.json"))
    return session, tokenizer


def infer(session, tokenizer, question, context):
    pair = tokenizer.encode(question, context)
    if len(pair.ids) > 512:
        raise ValueError("Unregistered truncation would be required")
    inputs = {"input_ids": pair.ids, "attention_mask": pair.attention_mask, "token_type_ids": pair.type_ids}
    feed = {field.name: np.array([inputs[field.name]], dtype=np.int64) for field in session.get_inputs()}
    wall = time.perf_counter()
    cpu = time.process_time()
    start, end = session.run(["start_logits", "end_logits"], feed)
    timing = (time.perf_counter() - wall, time.process_time() - cpu)
    start, end = start[0], end[0]
    pos = [i for i, seq in enumerate(pair.sequence_ids) if seq == 1 and not pair.special_tokens_mask[i]]
    if not pos or pos != list(range(pos[0], pos[-1] + 1)):
        raise ValueError("Non-contiguous or empty context")
    best, best_i, best_j = float("-inf"), None, None
    for i in pos:
        upper = min(i + 30, pos[-1] + 1)
        j = i + int(np.argmax(end[i:upper]))
        score = float(start[i]) + float(end[j])
        if score > best:
            best, best_i, best_j = score, i, j
    if pair.ids[0] != tokenizer.token_to_id("<s>"):
        raise ValueError("Expected first token to be the RoBERTa classifier token")
    null = float(start[0]) + float(end[0])
    return {"margin": round(best - null, 7), "span_chars": [pair.offsets[best_i][0], pair.offsets[best_j][1]],
            "tokens": len(pair.ids)}, timing


def summarize(rows):
    totals = {}
    for name in ("rumbo", "squad2"):
        selected = [r for r in rows if r["set"] == name]
        if len({r["id"] for r in selected}) != len(selected):
            raise ValueError("Repeated case in a single cohort")
        by_question = {"all": selected}
        if name == "rumbo":
            for kind in ("auxiliary_first", "other"):
                by_question[kind] = [r for r in selected if r["question_type"] == kind]
        totals[name] = {}
        for kind, group in by_question.items():
            by_threshold = {}
            for threshold in (-5, 0, 5, "always_support"):
                counts = Counter({"correct_support": 0, "correct_review": 0, "unsupported_assertion": 0, "needless_review": 0})
                for item in group:
                    supported = threshold == "always_support" or item["margin"] > threshold
                    if item["supported"]:
                        counts["correct_support" if supported else "needless_review"] += 1
                    else:
                        counts["unsupported_assertion" if supported else "correct_review"] += 1
                by_threshold[str(threshold)] = dict(counts)
            totals[name][kind] = {"n": len(group), "thresholds": by_threshold}
    return totals


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")


def run(cache, out):
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    session, tokenizer = build(cache)
    startup = time.perf_counter() - t0
    controls, eligibility = control(cache, tokenizer)
    timings = {"initialization_wall_seconds": startup}
    rows = []
    for name, cases in (("rumbo", product()), ("squad2", controls)):
        wall, cpu = 0.0, 0.0
        for key, question, passage, group, supported in cases:
            prediction, delta = infer(session, tokenizer, question, passage)
            wall += delta[0]
            cpu += delta[1]
            rows.append({"set": name, "id": key, "group": group, "supported": supported, **prediction,
                         "question_type": "auxiliary_first" if AUXILIARY.match(question.strip()) else "other"})
        timings[name] = {"inference_wall_seconds": wall, "inference_cpu_seconds": cpu, "n": len(cases)}
    write(out / "predictions.json", rows)
    write(out / "summary.json", summarize(rows))
    write(out / "eligibility.json", eligibility)
    write(out / "timings.json", timings)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["run", "rescore"])
    p.add_argument("--cache", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.action == "run":
        run(args.cache, args.out)
    else:
        rows = json.loads((args.out / "predictions.json").read_bytes())
        if summarize(rows) != json.loads((args.out / "summary.json").read_bytes()):
            raise SystemExit("Saved summary differs")
        print("Reproduced thresholds and question subgroups for", len(rows), "predictions.")
