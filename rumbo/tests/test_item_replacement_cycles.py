"""Item replacement links must be acyclic before they retire record history."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import quiet_activity_log  # noqa: F401
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "record.py"
sys.path.insert(0, str(ROOT / "scripts"))
import record  # noqa: E402


def item(item_id, replaces=None, quote="The budget is $100."):
    value = {"id": item_id, "text": quote, "quote": quote, "status": "commitment"}
    if replaces is not None:
        value["replaces"] = replaces
    return value


def document(items):
    return {"version": 1, "objective": {"text": "Plan", "quote": "Plan the work."},
            "items": items, "checks": []}


class ItemReplacementCycleTests(unittest.TestCase):
    def test_self_replacement_is_rejected(self):
        self.assertEqual(record.validate_record(document([item("A", ["A"])])), [
            "items[0].replaces: RECORD_BAD_REF: replaces must not form a cycle",
        ])

    def test_only_members_of_a_multi_item_cycle_are_rejected(self):
        items = [item("A", ["B"]), item("B", ["A"]), item("C", ["A"])]
        faults = record.validate_record(document(items))
        self.assertEqual(faults, [
            "items[0].replaces: RECORD_BAD_REF: replaces must not form a cycle",
            "items[1].replaces: RECORD_BAD_REF: replaces must not form a cycle",
        ])

    def test_valid_chain_and_noncycle_item_remain_valid(self):
        items = [item("A"), item("B", ["A"]), item("C", ["B"]), item("D", ["A"])]
        self.assertEqual(record.validate_record(document(items)), [])
        self.assertEqual(record._item_replacements(items), {"A": ["B", "D"], "B": ["C"]})

    def test_malformed_replaces_is_reported_without_cycle_checker_crashing(self):
        cases = [
            (item("A", {"id": "A"}),
             "items[0].replaces: RECORD_BAD_REF: replaces must be a list of item ids"),
            (item("A", [["A"]]),
             "items[0].replaces[0]: RECORD_BAD_REF: replace an id that exists in items"),
            (item("A", ["missing"]),
             "items[0].replaces[0]: RECORD_BAD_REF: replace an id that exists in items"),
        ]
        for value, expected in cases:
            with self.subTest(replaces=value.get("replaces")):
                self.assertEqual(record.validate_record(document([value])), [expected])

        malformed_id = item(["A"], ["A"])
        self.assertEqual(record.validate_record(document([malformed_id])), [
            "items[0].id: RECORD_MISSING_FIELD: id must be a string",
            "items[0].replaces[0]: RECORD_BAD_REF: replace an id that exists in items",
        ])

    def test_long_chain_and_cycle_are_checked_iteratively(self):
        count = 20000
        items = [item("I%d" % index, ["I%d" % (index - 1)] if index else None)
                 for index in range(count)]
        self.assertEqual(record.validate_record(document(items)), [])
        items[0]["replaces"] = ["I%d" % (count - 1)]
        faults = record.validate_record(document(items))
        self.assertEqual(len(faults), count)

    def test_cli_rejects_a_cycle_before_source_evaluation(self):
        with tempfile.TemporaryDirectory(prefix="rumbo item replacement cycle ") as directory:
            record_path = Path(directory) / ".rumbo" / "record.json"
            record_path.parent.mkdir()
            value = document([item("A", ["A"])])
            value["checks"] = [{"id": "C1", "kind": "within_budget", "label": "budget",
                                "amounts": [100], "total_cap": 100, "refs": ["A"]}]
            record_path.write_text(json.dumps(value), encoding="utf-8")
            for command in ("validate", "check"):
                with self.subTest(command=command):
                    result = subprocess.run(
                        [sys.executable, "-B", str(SCRIPT), command, "--record", str(record_path)],
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(result.stdout.strip(),
                                     "items[0].replaces: RECORD_BAD_REF: replaces must not form a cycle")


if __name__ == "__main__":
    unittest.main()
