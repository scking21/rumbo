"""Supplemental check of what two equal reads and a historical witness can establish."""

import argparse
import json
from pathlib import Path

from capture import WitnessJournal
from exercise import ARCHIVES, KEY

HERE = Path(__file__).resolve().parent


def measure():
    raw = (ARCHIVES / "anthropic-uuid/original.jsonl").read_bytes()
    lines = raw.splitlines(keepends=True)
    first, second = (json.loads(lines[i]) for i in (1, 3))
    session = first["sessionId"]
    quote = first["message"]["content"]
    prefix = b"".join(lines[:2])
    journal = WitnessJournal(KEY)
    a = journal.observe_row(session, first["uuid"], lambda: prefix)
    b = journal.observe_row(session, second["uuid"], lambda: prefix)
    after_append = journal.observe_row(session, second["uuid"], lambda: raw)
    remaining = b"".join(lines[2:])
    after_removal = journal.observe_row(session, first["uuid"], lambda: remaining)
    historical = journal.inspect(quote, a)
    assert a and not b and after_append and not after_removal
    assert historical["display"] == "witnessed_exact_text" and historical["binding"] == "unbound"
    return {
        "syntactically_complete_prefix": {
            "physical_rows_supplied": 2,
            "full_fixture_rows": len(lines),
            "supplied_first_id_observed": bool(a),
            "supplied_later_id_observed": bool(b),
            "later_id_after_append_observed": bool(after_append),
        },
        "first_id_after_its_row_was_removed": {
            "fresh_row_observation": after_removal, "historical_text_check": historical,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("capture", "replay"))
    mode = parser.parse_args().mode
    raw = (json.dumps(measure(), indent=2, sort_keys=True) + "\n").encode()
    dest = HERE / "evidence/limits.json"
    if mode == "capture":
        with dest.open("xb") as file:
            file.write(raw)
    elif dest.read_bytes() != raw:
        raise SystemExit("Supplemental replay differs")
    print("Verified line-aligned prefix and historical witness controls")


if __name__ == "__main__":
    main()
