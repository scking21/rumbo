"""Keep enough recorded wording in a compact summary to check what the user chose."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"


class IntentSummaryTests(unittest.TestCase):
    def show(self, items, limit=1500):
        record = {"version": 1, "objective": {"text": "Pick a venue", "quote": "Help us pick a venue."},
                  "items": items, "checks": []}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            path.write_text(json.dumps(record), encoding="utf-8")
            output = subprocess.run([sys.executable, str(SCRIPT), "show", "--record", str(path),
                                     "--max-chars", str(limit)], input="", capture_output=True,
                                    text=True, check=True, timeout=10).stdout
        return output.splitlines()[1:-1]

    def test_summary_shows_the_evidence_for_a_rejection_and_a_scoped_trial(self):
        refusal = "Rule out the ballroom."
        trial = 'Try the "lounge" for a week.\nThen we can decide.'
        lines = self.show([
            {"id": "I1", "status": "rejected", "text": "Ballroom", "quote": refusal},
            {"id": "I2", "status": "authorized", "text": "Use the lounge", "quote": trial},
        ])
        self.assertIn("[rejected] I1 Ballroom", lines)
        self.assertIn("[authorized] I2 Use the lounge", lines)
        self.assertIn("Recorded quote I1: " + json.dumps(refusal), lines)
        self.assertIn("Recorded quote I2: " + json.dumps(trial), lines)

    def test_replaced_rejection_and_finished_trial_do_not_supply_current_evidence(self):
        lines = self.show([
            {"id": "I1", "status": "rejected", "text": "Community center", "quote": "Rule it out."},
            {"id": "I2", "status": "done", "text": "Trial over", "quote": "We ran the preview."},
            {"id": "I3", "status": "commitment", "text": "Community center",
             "quote": "I've changed my mind. Book the community center.", "replaces": ["I1"]},
        ])
        shown = "\n".join(lines)
        for retired in ("I1", "I2", "Rule it out.", "We ran the preview."):
            self.assertNotIn(retired, shown)
        self.assertIn("[commitment] I3 Community center", lines)
        self.assertIn("I've changed my mind. Book the community center.", shown)

    def test_long_quote_cannot_hide_status_rows_or_lose_its_qualifier(self):
        limit = 260
        long_quote = "I authorize the preview " + ("with the venue team " * 25) + "only until Tuesday."
        lines = self.show([
            {"id": "I1", "status": "commitment", "text": "Schedule a preview", "quote": long_quote},
            {"id": "I2", "status": "preference", "text": "Library", "quote": "I like the library."},
        ], limit)
        shown = "\n".join(lines)
        self.assertIn("[commitment] I1 Schedule a preview", lines)
        self.assertIn("[preference] I2 Library", lines)
        self.assertNotIn("I authorize the preview", shown)
        self.assertIn('Recorded quote I2: "I like the library."', lines)
        self.assertIn("…(omitted)", lines)
        self.assertLessEqual(len(shown), limit + len("…(truncated)"))


if __name__ == "__main__":
    unittest.main()
