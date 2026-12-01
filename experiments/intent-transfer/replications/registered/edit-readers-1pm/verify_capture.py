"""Verify masked inputs and original reader submissions without computing scores."""
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    design = read_json(HERE / "design.json")
    originals = HERE.parent / "edit-transfer-1pm.json"
    assignments = HERE / "assignments.json"
    assert digest(originals) == design["source_sha256"]
    assert digest(assignments) == design["assignments_sha256"]
    cases = {row["case_id"]: row for row in read_json(originals)["cases"]}
    rows = read_json(assignments)
    covered = Counter(row["case_id"] for row in rows)
    assert len(rows) == 36
    assert covered == Counter({key: 2 for key in cases})
    tokens = {row["token"]: row for row in rows}
    assert len(tokens) == len(rows)
    receipts = read_json(HERE / "returned-receipts.json")["receipts"]
    assert {r["reader"] for r in receipts} == {r["reader"] for r in rows}
    for receipt in receipts:
        reader = receipt["reader"]
        screens = read_json(HERE / f"{reader}.json")["screens"]
        path = HERE / receipt["file"]
        assert digest(path) == receipt["sha256"]
        answers = [json.loads(line) for line in path.read_text().splitlines()]
        assert len(answers) == len(screens) == receipt["decisions"] == 12
        assert [s["token"] for s in screens] == [r["token"] for r in answers]
        expected_tokens = {key for key, row in tokens.items() if row["reader"] == reader}
        assert expected_tokens == {s["token"] for s in screens}
        for screen in screens:
            original = cases[tokens[screen["token"]]["case_id"]]
            assert screen == {"token": screen["token"], "request": original["request"],
                              "printed_sheet": original["printed_sheet"], "live_board": original["live_board"]}
    print("Verified 18 original cases, 36 masked screens and 36 ordered live responses.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization to enable integrity checks.")
    verify()
