"""Shared file snapshots and literal tabular handoffs."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import record


class SharedEvidenceTests(unittest.TestCase):
    def test_each_path_observed_once_at_its_last_binding(self):
        with tempfile.TemporaryDirectory() as root:
            report = Path(root) / "report"
            report.write_bytes(b"approved")
            other = Path(root) / "appendix"
            other.write_bytes(b"appendix")
            expected = hashlib.sha256(report.read_bytes()).hexdigest()
            kinds = [("report", "0" * 64), ("appendix", hashlib.sha256(other.read_bytes()).hexdigest()),
                     ("report", expected), ("report", expected)]
            rows = [dict(id=str(i), text="Check the draft", owner="author", status="verified",
                         acceptance="Matches the reviewed bytes", evidence="Reviewed",
                         artifacts=[dict(path=name, sha256=digest)]) for i, (name, digest) in enumerate(kinds)]
            packet = dict(target="Draft review", outcomes=rows)
            with patch.object(record, "_artifact_observation", wraps=record._artifact_observation) as observe:
                result = record.outcome_report(packet, root)
            self.assertEqual([c.args[1]["path"] for c in observe.call_args_list], ["appendix", "report"])
            self.assertEqual([r["artifacts"][0]["state"] for r in result["outcomes"]],
                             ["stale", "current", "current", "current"])
            report.write_bytes(b"modified")
            again = record.outcome_report(packet, root)
            self.assertEqual(again["outcomes"][-1]["artifacts"][0]["state"], "stale")
            report.unlink()
            missing = record.outcome_report(packet, root)["outcomes"]
            self.assertEqual([missing[i]["artifacts"][0]["state"] for i in (0, 2, 3)], ["missing"] * 3)

    def test_oversized_integer_in_either_source_or_result_needs_review(self):
        spec = dict(kind="csv_value", source="data.csv", target="out.json", source_ref="input",
                    target_ref="output", policy_ref="policy", column="role", equals="selected",
                    value_column="seats", count_field="total")
        instructions = [("input", "Use data.csv as the authoritative source."),
                        ("output", "Save the result as out.json."),
                        ("policy", "Read the seats value where role equals selected.")]
        packet = dict(items=[dict(id=key, quote=text, scope="total", status="authorized")
                             for key, text in instructions])
        huge = "1" * (record.MAX_INTEGER_DIGITS + 1)
        with tempfile.TemporaryDirectory() as root:
            for csv_value, json_value in [(huge, "1"), ("1", huge), ("1", "1")]:
                contents = {"data.csv": "role,seats\nselected," + csv_value + "\n",
                            "out.json": '{"source":"data.csv","total":' + json_value + '}'}
                bindings = []
                for name, content in contents.items():
                    raw = content.encode()
                    (Path(root) / name).write_bytes(raw)
                    bindings.append(dict(path=name, sha256=hashlib.sha256(raw).hexdigest()))
                outcome = dict(id="total", source_check=spec, artifacts=bindings)
                grade = record._source_check_result(packet, outcome, root)
                self.assertEqual(grade["state"], "passed" if csv_value == json_value else "unverified")
                if grade["state"] == "unverified":
                    self.assertIn("digit limit", grade["detail"])

    def test_table_checks_every_value_and_role(self):
        rows = [["Status", "Count"], ["Admitted", "0"], ["Waitlisted", "17"]]
        table = "| Status | Count |\n| :--- | ---: |\n| Admitted | 0 |\n| Waitlisted | 17 |\n"
        self.assertTrue(record._csv_markdown_matches(rows, table))
        for bad in (table.replace("Admitted | 0", "Admitted | 17"), table.replace("Waitlisted", "Admitted"),
                    table.replace("Status", "State"), table.replace("---:", "123"), table + "| More | 0 |\n"):
            with self.subTest(bad=bad):
                self.assertFalse(record._csv_markdown_matches(rows, bad))
        for cells in ([["x"], ["a|b"]], [["x"], ["line\nbreak"]], [["x"], [" padded "]]):
            self.assertFalse(record._csv_markdown_matches(cells, "| x |\n| --- |\n| value |"))
