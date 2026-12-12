"""The explicit corrections review should preserve the name of the selected item."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"


class CorrectionIdentifiers(unittest.TestCase):
    def review(self, choices, *turns):
        items = [dict(id=str(i), status="authorized", text=t, quote=t) for i, t in enumerate(choices)]
        record = json.dumps(dict(objective=dict(text="Review.", quote="Review."), items=items))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.json"
            path.write_text(record, encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "corrections", "--trace", "--record", str(path)],
                input=json.dumps([*choices, *turns]), text=True, capture_output=True, check=True)
            self.assertEqual(path.read_text(encoding="utf-8"), record)
        result = json.loads(completed.stdout)
        self.assertIs(result["record_changed"], False)
        self.assertIs(result["verified_provenance"], False)
        return [row["item_id"] for row in result["pending"]], result["mentions"]

    def test_terminal_letter_is_part_of_the_name(self):
        choices = ["Publish guide A.", "Publish guide B."]
        self.assertEqual(self.review(choices, "Cancel guide A."), (["0"], [{"item_id": "0", "turns": [3]}]))
        self.assertEqual(self.review(choices, "Guide A is cancelled.")[0], ["0"])
        self.assertEqual(self.review(choices, "Cancel guide A.", choices[0])[0], [])
        self.assertEqual(self.review(choices, "Cancel guide A if it rains.")[0], [])

    def test_article_and_identifier_are_distinct(self):
        choices = ["Publish a guide.", "Publish a poster."]
        self.assertEqual(self.review(choices, "Cancel a guide.")[0], ["0"])
        self.assertEqual(self.review(choices, "Cancel guide A.")[0], [])
        self.assertEqual(self.review(choices, "Cancel a guide. Would you confirm?")[0], ["0"])

    def test_article_after_an_action_and_label_before_a_qualifier(self):
        titles = ["Publish A Red Guide.", "Publish A Blue Guide."]
        self.assertEqual(self.review(titles, "Revoke publication of the red guide.")[0], ["0"])
        titles = ["Please deliver A Red Guide.", "Please deliver A Blue Guide."]
        self.assertEqual(self.review(titles, "Revoke delivery of the red guide.")[0], ["0"])
        titles = ["Publish guide a for print.", "Publish guide b for print."]
        self.assertEqual(self.review(titles, "Cancel guide a.")[0], ["0"])

    def test_whole_named_values(self):
        for chosen, other in (("guide.a", "guide.b"), ("2.1", "2.10"), ("$1", "$1,000"), ("20%", "200%")):
            with self.subTest(chosen=chosen):
                choices = ["Approve " + label + "." for label in (chosen, other)]
                self.assertEqual(self.review(choices, "Cancel " + chosen + ".")[0], ["0"])
