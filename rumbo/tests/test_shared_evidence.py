"""Shared file snapshots and literal tabular handoffs."""
import hashlib
import json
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

    def test_shared_csv_counts_check_each_scope_and_reread_changes(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "roster.csv"
            raw = b"badge,role\n1,admitted\n2,waitlisted\n3,waitlisted\n"
            path.write_bytes(raw)
            source_hash = hashlib.sha256(raw).hexdigest()
            items, outcomes = [], []
            for scope, role, count in [("entry", "admitted", 1), ("queue", "waitlisted", 2),
                                       ("empty", "absent", 0), ("paused", "on-hold", 0)]:
                target = scope + ".json"
                body = json.dumps({"source": path.name, "count": count}).encode()
                (Path(root) / target).write_bytes(body)
                policy = "Count rows in roster.csv where role equals %s." % role
                output = "Save the result as %s." % target
                for label, quote in [("policy", policy), ("output", output)]:
                    items.append(dict(id=scope + label, status="authorized", scope=scope, quote=quote))
                outcomes.append(dict(id=scope, owner="desk", text="Count this role", acceptance="Agrees with the roster",
                                     status="verified", evidence="Reviewed", artifacts=[
                                         dict(path=path.name, sha256=source_hash),
                                         dict(path=target, sha256=hashlib.sha256(body).hexdigest())],
                                     source_check=dict(kind="csv_count", source=path.name, target=target,
                                                       source_ref=scope + "policy", policy_ref=scope + "policy",
                                                       target_ref=scope + "output", column="role", equals=role,
                                                       count_field="count")))
            items.append(dict(id="pause", status="commitment", scope="paused", quote="Hold paused.json until I approve."))
            packet = dict(items=items, outcomes=outcomes, target="Admission report")
            with patch.object(record, "_bound_source_bytes", wraps=record._bound_source_bytes) as reader:
                rows = record.outcome_report(packet, root)["outcomes"]
            paths = [call.args[1]["path"] for call in reader.call_args_list]
            self.assertEqual(paths.count(path.name), 1)
            self.assertNotIn("paused.json", paths)
            self.assertEqual([row["source_check"].get("expected_count") for row in rows], [1, 2, 0, None])
            self.assertEqual(rows[-1]["source_check"]["state"], "unconfirmed")
            outcomes[1]["artifacts"][0]["sha256"] = "0" * 64
            rows = record.outcome_report(packet, root)["outcomes"]
            self.assertEqual([row["effective_status"] for row in rows], ["verified", "runnable", "verified", "runnable"])
            path.write_bytes(raw.replace(b"admitted", b"accepted"))
            rows = record.outcome_report(packet, root)["outcomes"]
            self.assertTrue(all(row["effective_status"] == "runnable" for row in rows))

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
