"""Run policies on blinded packets, then score emitted proposals against the separate key."""
import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from policy import parse, propose

BASE = Path(__file__).resolve().parent
ARMS = ("leading", "confidence", "pooled")


def read_rows(filename):
    with (BASE / filename).open() as handle:
        return [json.loads(line) for line in handle]


def outcomes(packets, threshold=75):
    return {(p["id"], arm): propose(p["alternatives"], arm, threshold)
            for p in packets for arm in ARMS}


def score(row, key):
    if row["kind"] == "record":
        return "exact" if row["intent"] == key["intent"] else "wrong"
    return row["kind"]


def summaries(proposals, keys):
    groups = defaultdict(Counter)
    scored = []
    for (case_id, arm), row in sorted(proposals.items()):
        key = keys[case_id]
        verdict = score(row, key)
        counts = groups[key["split"], arm]
        counts[verdict] += 1
        counts["n"] += 1
        counts["mistaken_grant"] += int(verdict == "wrong" and row["intent"]["allowed"]
                                        and not key["intent"]["allowed"])
        counts["includes_source"] += int(verdict == "focused" and key["intent"] in row["options"])
        scored.append({"id": case_id, "arm": arm, "split": key["split"], "condition": key["condition"],
                       "verdict": verdict, "proposal": row})
    return groups, scored


def csv_output(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def validate(packets, keys):
    assert len(packets) == len(keys) == len({p["id"] for p in packets}) == 128
    assert set(keys) == {p["id"] for p in packets}
    assert Counter(k["split"] for k in keys.values()) == {
        "development": 32, "routine": 48, "difficult": 48}
    for packet in packets:
        assert set(packet) == {"id", "alternatives"}
        alts = packet["alternatives"]
        assert len(alts) == len({alt["text"] for alt in alts}) == 5
        assert all(set(alt) == {"weight", "text"} for alt in alts)
    for key in keys.values():
        source = parse(key["source"])
        assert source is not None and vars(source) == key["intent"]


def main():
    argparser = argparse.ArgumentParser(description=__doc__)
    argparser.add_argument("--verify", action="store_true")
    args = argparser.parse_args()
    packets = read_rows("packets.jsonl")
    proposals = outcomes(packets)
    keys = {key["id"]: key for key in read_rows("keys.jsonl")}
    validate(packets, keys)
    groups, rows = summaries(proposals, keys)
    results = []
    for (split, arm), c in sorted(groups.items()):
        records = c["exact"] + c["wrong"]
        results.append({"split": split, "arm": arm, "n": c["n"], "exact": c["exact"],
                        "wrong": c["wrong"], "questions": c["repeat"] + c["focused"],
                        "focused": c["focused"], "focused_includes_source": c["includes_source"],
                        "mistaken_grant": c["mistaken_grant"], "direct_error_pct":
                        round(100*c["wrong"]/records, 2) if records else ""})
    sweep = []
    for threshold in range(0, 101, 5):
        trial, _ = summaries(outcomes(packets, threshold), keys)
        for (split, arm), counts in sorted(trial.items()):
            if arm == "leading":
                continue
            sweep.append({"split": split, "threshold": threshold, "arm": arm,
                          "exact": counts["exact"], "wrong": counts["wrong"],
                          "questions": counts["repeat"] + counts["focused"]})
    failures = [
        {"id": r["id"], "split": r["split"], "condition": r["condition"], "arm": r["arm"],
         "source": keys[r["id"]]["source"], "proposed": r["proposal"]["text"]}
        for r in rows if r["verdict"] == "wrong"
    ]
    files = {
        "summary.csv": csv_output(results),
        "outcomes.jsonl": "".join(json.dumps(r) + "\n" for r in rows),
        "failures.csv": csv_output(failures),
        "thresholds.csv": csv_output(sweep),
    }
    for filename, content in files.items():
        path = BASE / filename
        if args.verify:
            if path.read_text() != content:
                raise SystemExit(f"Changed result: {filename}")
        else:
            path.write_text(content)
    print(files["summary.csv"].rstrip())


if __name__ == "__main__":
    main()
