"""Seal first native proposals and the states left by actual atomic mock-record edits."""
import argparse
import json
from pathlib import Path
import tempfile

from prepare import HERE, dump, emit, sha
from state import execute


def only_keys(pairs):
    out = {}
    for key, val in pairs:
        if key in out:
            raise ValueError("Duplicate JSON key")
        out[key] = val
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("capture", "replay"))
    args = ap.parse_args()
    results = []
    return_sha = {}
    with tempfile.TemporaryDirectory() as directory:
        record = Path(directory) / "plan.json"
        for file in sorted((HERE / "packets").glob("*.json")):
            desk = file.stem
            ret = (HERE/"returns"/file.name).read_bytes()
            return_sha[desk] = sha(ret)
            try:
                answers = json.loads(ret, object_pairs_hook=only_keys)
                if not isinstance(answers, dict):
                    raise ValueError("Desk return is not an object")
            except (ValueError, TypeError):
                answers = {}
            packet = json.loads(file.read_bytes())
            for case in packet["cases"]:
                initial = case["plan"]
                record.write_bytes(dump(initial))
                proposal = answers.get(case["case"])
                trial = execute(desk.split("-")[0], initial, proposal, case["catalog"], case["owners"])
                if trial["accepted"]:
                    staged = record.with_suffix(".pending")
                    staged.write_bytes(dump(trial["state"]))
                    staged.replace(record)
                assert json.loads(record.read_bytes()) == trial["state"]
                results.append({"desk": desk, "case": case["case"], "proposal": proposal,
                                "initial": initial, "trial": trial, "final_record_sha256": sha(record.read_bytes())})
    assert len(results) == 32
    rows = b"".join((json.dumps(r, sort_keys=True) + "\n").encode() for r in results)
    seal = {"actions_sha256": sha(rows), "first_return_sha256": return_sha, "actions": len(results)}
    emit(HERE/"evidence/actions.jsonl", rows, args.mode)
    emit(HERE/"evidence/action-seal.json", dump(seal), args.mode)
    print(sha(dump(seal)), "32 first native edits")


if __name__ == "__main__":
    main()
