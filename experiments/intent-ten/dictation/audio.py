"""Scoring works offline with the standard library. Use --decode to regenerate PCM and hypotheses."""
import argparse
import hashlib
import itertools
import json
import math
import random
import struct
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from policy import parse, propose, repeat
from run import ARMS, BASE, csv_output, score

GRAMMAR = """#JSGF V1.0;
grammar printer;
public <job> = [please] you (can | can't | cannot | can not) print (sixteen | sixty)
               labels from (oak | pine | pear | pair) [please];
"""
NUMBERS = {"sixteen": 16, "sixty": 60}


def noisy(audio, seed):
    source = [sample[0] for sample in struct.iter_unpack("<h", audio)]
    rng = random.Random(seed)
    noise = [rng.gauss(0, 1) for _ in source]
    scale = math.sqrt(sum(s*s for s in source) / (10 * sum(n*n for n in noise)))
    mixed = [max(-32768, min(32767, round(s + n*scale))) for s, n in zip(source, noise)]
    return struct.pack(f"<{len(mixed)}h", *mixed)


def synthesize(text, voice, tmp):
    path = tmp / "input.txt"
    path.write_text(text)
    return subprocess.check_output([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"flite=textfile={path}:voice={voice}",
        "-ar", "16000", "-ac", "1", "-f", "s16le", "pipe:1",
    ])


def decode(audio, gram_path):
    from pocketsphinx import Decoder
    decoder = Decoder(jsgf=str(gram_path), loglevel="ERROR")
    decoder.start_utt()
    decoder.process_raw(audio, False, True)
    decoder.end_utt()
    scores = {}
    for hyp in itertools.islice(decoder.nbest() or (), 300):
        if hyp is not None and hyp.hypstr and hyp.score > 0:
            scores.setdefault(hyp.hypstr, hyp.score)
        if len(scores) == 5:
            break
    return [{"text": text, "score": s} for text, s in scores.items()]


def generate():
    from importlib.metadata import version
    if version("pocketsphinx") != "5.0.4":
        raise RuntimeError("Regenerate using PocketSphinx 5.0.4")
    cases = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        grammar_path = tmp / "printer.gram"
        grammar_path.write_text(GRAMMAR)
        combinations = itertools.product(("slt", "rms"), ("can", "can't"), NUMBERS,
                                         ("Oak", "Pine", "Pear", "Pair"))
        for idx, (voice, modal, number, design) in enumerate(combinations):
            source = f"You {modal} print {number} labels from {design}."
            clean = synthesize(source, voice, tmp)
            for condition in ("clean", "noise"):
                pcm = clean if condition == "clean" else noisy(clean, 52107 + idx)
                hypotheses = decode(pcm, grammar_path)
                cases.append({"id": f"a{idx:02d}-{condition}", "voice": voice, "condition": condition,
                              "source": source, "intent": {"allowed": modal == "can",
                                                           "quantity": NUMBERS[number], "design": design},
                              "pcm_sha256": hashlib.sha256(pcm).hexdigest(), "raw": hypotheses})
    return cases


def normalize(hypotheses):
    if not hypotheses:
        return []
    scores = [item["score"] for item in hypotheses]
    if scores != sorted(scores, reverse=True):
        raise ValueError("N-best entries arrived out of descending score order")
    exact = [100*s/sum(scores) for s in scores]
    whole = [math.floor(w) for w in exact]
    remainder_order = sorted(range(len(whole)), key=lambda i: -(exact[i] - whole[i]))
    for i in remainder_order[:100-sum(whole)]:
        whole[i] += 1
    results = []
    for hyp, weight in zip(hypotheses, whole):
        text = hyp["text"].removeprefix("please ").removesuffix(" please").replace("can not ", "cannot ")
        if weight:
            results.append({"text": text, "weight": weight})
    return results


def evaluate(cases):
    rows, summary = [], defaultdict(Counter)
    for case in cases:
        alternatives = normalize(case["raw"])
        proposals = {arm: propose(alternatives, arm) if alternatives else repeat() for arm in ARMS}
        possible = [parse(item["text"]) for item in alternatives]
        supported = any(intent and vars(intent) == case["intent"] for intent in possible)
        for arm, proposal in proposals.items():
            verdict = score(proposal, case)
            c = summary[case["condition"], arm]
            c[verdict] += 1
            c["contains_intent"] += int(supported)
            c["focused_includes_source"] += int(verdict == "focused" and case["intent"] in proposal["options"])
            c["mistaken_grant"] += int(verdict == "wrong" and proposal["intent"]["allowed"]
                                       and not case["intent"]["allowed"])
            rows.append({"id": case["id"], "arm": arm, "verdict": verdict, "proposal": proposal})
    stats = [
        {"condition": condition, "arm": arm, "exact": c["exact"], "wrong": c["wrong"],
         "questions": c["focused"] + c["repeat"], "focused": c["focused"],
         "focused_includes_source": c["focused_includes_source"], "contains_intent": c["contains_intent"],
         "mistaken_grant": c["mistaken_grant"]}
        for (condition, arm), c in sorted(summary.items())
    ]
    return rows, stats


def jsonl(rows):
    return "".join(json.dumps(r) + "\n" for r in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decode", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    raw = BASE / "audio_hypotheses.jsonl"
    files = {}
    if args.decode:
        cases = generate()
        files[raw] = jsonl(cases)
    else:
        cases = [json.loads(line) for line in raw.read_text().splitlines()]
    assert len(cases) == len({c["id"] for c in cases}) == 64
    rows, stats = evaluate(cases)
    files[BASE / "audio_outcomes.jsonl"] = jsonl(rows)
    files[BASE / "audio_summary.csv"] = csv_output(stats)
    for path, content in files.items():
        if args.verify:
            if content != path.read_text():
                raise SystemExit(f"Changed result: {path.name}")
        else:
            path.write_text(content)
    print(csv_output(stats).rstrip())


if __name__ == "__main__":
    main()
