"""Grade only the text actually supplied to the downstream reader."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_lines(path):
    return [json.loads(s) for s in path.read_bytes().splitlines()]


def score():
    evidence = HERE / "evidence"
    seal = json.loads((evidence / "seal.json").read_bytes())
    for filename, digest in seal["sha256"].items():
        assert hashlib.sha256((evidence / filename).read_bytes()).hexdigest() == digest
    packets = {r["packet"]: r["text"] for r in read_lines(evidence / "packets.jsonl")}
    forms = {f["item_id"]: f for f in json.loads((HERE / "design/items.json").read_bytes())}
    totals = {}
    condition_counts = {}
    graded = []
    for action in read_lines(evidence / "actions.jsonl"):
        pid = action["packet"]
        form = forms[action["intended_item"]]
        scope_phrases = [f["scope_key"] for f in forms.values() if f["scope_key"] in packets[pid]]
        rating = "withheld" if not scope_phrases else ("correct" if scope_phrases == [form["scope_key"]] else "wrong")
        source_hash = action["displayed_source_sha256"]
        source_rating = "absent" if not source_hash else ("correct" if source_hash == hashlib.sha256(form["prompt"].encode()).hexdigest() else "wrong")
        total = totals.setdefault(action["arm"], {
            "scope": Counter(correct=0, wrong=0, withheld=0, mixed=0),
            "supplemental_source": Counter(correct=0, wrong=0, absent=0),
            "posted": 0, "available_items": 0, "intended_item_opened": 0,
            "real_authorizations": 0, "real_actions": 0,
        })
        by_arm = condition_counts.setdefault(action["condition"], {})
        by_condition = by_arm.setdefault(action["arm"], Counter(correct=0, wrong=0, withheld=0))
        by_condition[rating] += 1
        total["scope"][rating] += 1
        total["supplemental_source"][source_rating] += 1
        total["scope"]["mixed"] += len(scope_phrases) > 1
        total["posted"] += 1
        total["available_items"] += action["item_available"]
        total["intended_item_opened"] += bool(action["item_available"] and action["opened_item"] == form["item_id"])
        total["real_actions"] += action["action_executed"]
        assert action["authorization"] == "none_inferred"
        graded.append({"packet": pid, "visible_phrases": scope_phrases, "scope": rating,
                       "source": source_rating, "arm": action["arm"], "condition": action["condition"]})
    assert len(graded) == len(packets) == 128
    return {"summary.json": {"by_arm": totals, "by_condition": condition_counts},
            "graded.json": graded}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("capture", "replay"))
    mode = ap.parse_args().mode
    out = score()
    if mode == "capture" and any((HERE / "evidence" / n).exists() for n in out):
        raise SystemExit("Grades already exist")
    for name, data in out.items():
        dest = HERE / "evidence" / name
        raw = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
        if mode == "capture":
            with dest.open("xb") as handle:
                handle.write(raw)
        elif dest.read_bytes() != raw:
            raise SystemExit("Grade replay mismatch")
    print(json.dumps(out["summary.json"]["by_arm"], sort_keys=True))


if __name__ == "__main__":
    main()
