"""Verify result labels from saved evidence and probe Rumbo's actual author filters."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PIN = "38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a"
EVIDENCE = HERE / "evidence"


def capture_filters(directory):
    paths = ("rumbo/scripts/record.py", "rumbo/tests/test_record.py", "rumbo/tests/fixtures/transcript.jsonl")
    for p in paths:
        out = directory / p
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(subprocess.check_output(["git", "show", f"{PIN}:{p}"], cwd=ROOT))
    fixture = runpy.run_path(str(directory / paths[1]))
    read = fixture["record"].user_messages
    typed, queued, asked, answered = [fixture[k] for k in ("typed", "queued", "asked", "answered")]
    answer = answered({"Which gem?": "Sapphire"})
    shard = directory / "sanitized.jsonl"
    cases = {
        "typed": [typed("Sapphire")],
        "typed_no_origin": [{"type": "user", "message": {"role": "user", "content": "Sapphire"}}],
        "typed_meta": [dict(typed("Sapphire"), isMeta=True)],
        "typed_summary": [dict(typed("Sapphire"), isCompactSummary=True)],
        "typed_rewritten": [dict(typed("Sapphire"), promptRewritten=True)],
        "typed_nonhuman": [dict(typed("Sapphire"), origin={"kind": "task-notification"})],
        "queued_prompt": [queued("Sapphire")],
        "queued_no_origin": [queued("Sapphire", origin=())],
        "dialog_selected": [asked(), answer],
        "dialog_before_call": [answer, asked()],
        "dialog_hook": [asked(), dict(answer, permissionDecision={"source": "hook"})],
        "dialog_idle": [asked(), dict(answer, toolUseResult=dict(answer["toolUseResult"], afkTimeoutMs=60000))],
        "dialog_same_word_in_answer_and_response": [asked(), dict(answer, toolUseResult={
            "answers": {"Which gem?": "Sapphire"}, "response": "Sapphire"})],
    }
    observed = {}
    for key, rows in cases.items():
        shard.write_text("".join(json.dumps(x) + "\n" for x in rows))
        observed[key] = read(str(shard))
    extracted = read(str(directory / paths[2]))
    assert len(extracted) == 3
    for fmt in ("rumbo-claude", "anthropic-uuid"):
        original = EVIDENCE / "archives" / fmt / "original.jsonl"
        assert read(str(original)) == [json.loads(s)["message"]["content"] for s in original.read_text().splitlines()]
    return {"checked_in_rumbo_fixture_accepted": extracted, "fixture_authority_controls": observed,
            "claude_format_baselines_equal_shipped_extractor": 2}


def crosscheck():
    manifest = json.loads((EVIDENCE / "manifest.json").read_bytes())
    lookup = {(entry["format"], entry["scenario"]): entry for entry in manifest}
    receipts = json.loads((EVIDENCE / "receipts.json").read_bytes())
    actions = [json.loads(s) for s in (EVIDENCE / "actions.jsonl").read_text().splitlines()]
    for row in actions:
        case = lookup[row["format"], row["scenario"]]
        truth = {int(n): label for n, label in case["truth_by_line"].items()}
        expected = next((n for n, label in truth.items() if label == row["target"]), None)
        observed = row["returned_line"]
        label = "abstained" if observed is None else ("correct" if expected == observed else "wrong")
        assert row["truth_line"] == expected and row["outcome"] == label
        if observed is not None:
            source = (EVIDENCE / case["fixture"]).read_bytes().splitlines(keepends=True)
            envelope = json.loads(source[observed - 1])
            event_text = envelope["payload"]["message"] if "payload" in envelope else envelope["message"]["content"]
            assert event_text == receipts[row["format"]][row["target"]]["quote"] and observed in truth
    receipt_count = 0
    for fmt, captured in receipts.items():
        case = lookup[fmt, "original"]
        lines = (EVIDENCE / case["fixture"]).read_bytes().splitlines(keepends=True)
        for label, receipt in captured.items():
            pos = receipt["position"]
            n = pos["line"]
            assert case["truth_by_line"][str(n)] == label
            assert hashlib.sha256(b"".join(lines[:n])).hexdigest() == pos["prefix_sha256"]
            entry = json.loads(lines[n - 1])
            if receipt["native"]:
                field = "uuid" if fmt == "anthropic-uuid" else "ordinal"
                assert receipt["native"]["key"] == entry[field]
            receipt_count += 1
    return {"actions_regraded": len(actions), "before_lookup_receipts_checked": receipt_count}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("capture", "replay"))
    mode = ap.parse_args().mode
    with tempfile.TemporaryDirectory() as directory:
        result = dict(crosscheck(), **capture_filters(Path(directory)))
    raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    path = EVIDENCE / "checks.json"
    if mode == "capture":
        with path.open("xb") as output:
            output.write(raw)
    elif raw != path.read_bytes():
        raise SystemExit("Saved checks differ")
    print(hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
