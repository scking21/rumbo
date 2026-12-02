"""Accounting checks for cases not observed in the study's all-correct returns."""
import json
import tempfile
import unittest
from pathlib import Path

from replay import HERE, build


class AccountingTest(unittest.TestCase):
    def test_pairing_eligibility_and_error_types(self):
        # ID, gold, initial, other handoff, independent full history
        fixtures = [
            ("a", "A", "ASK", "B", "A"),
            ("b", "ASK", "ASK", "A", "B"),
            ("c", "A", "B", "B", "B"),
            ("d", "B", "A", None, None),
        ]
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            n, h = Path(tmp) / "native", Path(tmp) / "handoff"

            def encode(k, gold, arm, prediction):
                return json.dumps(dict(origin="author-a", author_id=k, gold=gold, arm=arm, prediction=prediction)) + "\n"

            n.write_text("".join(encode(k, g, "ordinary", f) for k, g, _, _, f in fixtures)
                         + encode("native-only", "B", "ordinary", "B"))
            h.write_text("".join(encode(k, g, "ordinary", i) for k, g, i, _, _ in fixtures)
                         + "".join(encode(k, g, "authority", o) for k, g, _, o, _ in fixtures if o is not None)
                         + encode("handoff-only", "B", "authority", "B"))
            result = json.loads(build(n, h)["metrics.json"])
            coverage = result["coverage"]
            self.assertEqual(coverage["intersection_count"], 4)
            self.assertEqual(coverage["native_only"][0]["author_id"], "native-only")
            self.assertEqual(coverage["handoff_only"][0]["author_id"], "handoff-only")
            self.assertEqual(coverage["handoff_missing_in_intersection"]["authority"][0]["author_id"], "d")
            ordinary = result["all"]["ordinary"]
            baseline = ordinary["handoff_only"]
            self.assertEqual((baseline["correct"], baseline["unnecessary_ask"], baseline["wrong_listed_action"]), (1, 1, 2))
            ask = ordinary["on_ask"]
            self.assertEqual((ask["reopened"], ask["helped"], ask["hurt"], ask["action_on_ask"]), (2, 1, 1, 1))
            self.assertEqual(ask["utility"]["0.25"]["points"], 0.5)
            self.assertEqual(ordinary["on_disagreement"]["reopened"], 2)
            full = ordinary["always_full"]
            self.assertEqual((full["n"], full["correct"], full["missing"], full["unsupported_action"]), (4, 1, 1, 2))
            self.assertEqual(result["all"]["authority"]["on_disagreement"]["missing"], 1)
            h.write_text(h.read_text() + encode("a", "A", "ordinary", "A"))
            with self.assertRaisesRegex(ValueError, "Duplicate outcome"):
                build(n, h)


if __name__ == "__main__":
    unittest.main()
