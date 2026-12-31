"""Keep enough recorded wording in a compact summary to check what the user chose."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import quiet_activity_log  # noqa: F401
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
sys.path.insert(0, str(SCRIPT.parent))
import record as record_module  # noqa: E402


class IntentSummaryTests(unittest.TestCase):
    def show(self, items, limit=1500, prompt=None):
        record = {"version": 1, "objective": {"text": "Pick a venue", "quote": "Help us pick a venue."},
                  "items": items, "checks": []}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            path.write_text(json.dumps(record), encoding="utf-8")
            output = subprocess.run([sys.executable, str(SCRIPT), "show", "--record", str(path),
                                     "--max-chars", str(limit)],
                                    input="" if prompt is None else json.dumps({"prompt": prompt}), capture_output=True,
                                    text=True, check=True, timeout=10).stdout
        lines = output.splitlines()
        self.assertEqual(lines[-2:], ["--- end rumbo record ---", record_module.ASK_NOTE])
        return lines[1:-2]

    def test_objective_and_item_with_reserved_looking_id_have_distinct_evidence(self):
        lines = self.show([{"id": "(objective)", "status": "draft", "text": "Sketch a floor plan",
                            "quote": "Please sketch it."}])
        self.assertIn('Recorded quote "(objective)": "Please sketch it."', lines)
        self.assertIn('Recorded objective quote: "Help us pick a venue."', lines)

    def test_multiline_paraphrase_and_scope_stay_on_their_own_status_row(self):
        lines = self.show([{"id": "Floor plan", "status": "draft", "text": "Plan A\nPlan B",
                            "scope": "One building\nTwo rooms", "quote": "Draft both layouts."}])
        self.assertIn(r'[draft] "Floor plan" "Plan A\nPlan B" (scope: "One building\nTwo rooms")', lines)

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
        for retired in ("I1", "Rule it out.", "We ran the preview.", "[commitment] I2"):
            self.assertNotIn(retired, shown)
        self.assertIn("[done] I2 Trial over", lines)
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

    def test_multiline_unicode_quote_fits_with_printable_words_intact(self):
        phrase = "会場は仮予約です。"
        quote = phrase * 14 + "\n後で確定します。"
        item = {"id": "J", "status": "authorized", "text": "Hold the room", "quote": quote}
        lines = self.show([item], limit=350)
        self.assertIn("Recorded quote J: " + json.dumps(quote, ensure_ascii=False), lines)

    def test_line_separators_and_surrogate_in_a_quote_round_trip_in_one_row(self):
        quote = "試行\u0085開始\u2028一旦停止\u2029再開\ud800終了"
        item = {"id": "J", "status": "draft", "text": "Trial", "quote": quote}
        lines = self.show([item])
        prefix = "Recorded quote J: "
        encoded, = [line[len(prefix):] for line in lines if line.startswith(prefix)]
        self.assertIn("試行", encoded)
        self.assertTrue(encoded.isprintable())
        self.assertEqual(json.loads(encoded), quote)

    def test_crowded_summary_keeps_recent_choices_from_different_statuses(self):
        items = [{"id": str(n), "text": "Keep plan number %02d." % n, "quote": "Use it.", "status": "commitment"}
                 for n in range(36)]
        items.extend([
            {"id": "try", "text": "Lounge", "scope": "preview only", "quote": "Try it.", "status": "authorized"},
            {"id": "no", "text": "Ballroom", "quote": "Rule it out.", "status": "rejected"},
        ])
        expected = ["Objective: Pick a venue", "[commitment] 35 Keep plan number 35.",
                    "[authorized] try Lounge (scope: preview only)", "[rejected] no Ballroom"]
        limit = len("\n".join(expected))
        self.assertEqual("\n".join(self.show(items, limit)), "\n".join(expected) + "…(truncated)")
        full = self.show(items, 10000)
        self.assertLess(full.index("[commitment] 0 Keep plan number 00."), full.index(expected[1]))
        self.assertLess(full.index(expected[1]), full.index(expected[2]))

    def test_crowded_summary_preserves_the_first_and_latest_choices_in_one_status(self):
        items = [{"id": "I%d" % n, "status": "commitment", "text": "Keep decision %d" % n,
                  "scope": "preview only", "quote": "Keep it for the preview."} for n in range(8)]
        expected = ["Objective: Pick a venue",
                    "[commitment] I7 Keep decision 7 (scope: preview only)",
                    "[commitment] I0 Keep decision 0 (scope: preview only)",
                    "[commitment] I6 Keep decision 6 (scope: preview only)",
                    "Not shown (lookup --item ID): I1, I2, I3, I4, I5"]
        limit = len("\n".join(expected[:4] + ["[commitment] I1 Keep decision 1 (scope: preview only)"]))
        shown = "\n".join(self.show(items, limit))
        self.assertEqual(shown, "\n".join(expected) + "…(truncated)")

    def test_crowded_summary_lists_the_ids_of_rows_that_did_not_fit(self):
        items = [{"id": "I%d" % n, "status": "commitment", "text": "Order badges for table %d" % n,
                  "quote": "Order them."} for n in range(60)]
        limit = 600
        lines = self.show(items, limit)
        shown = "\n".join(lines)
        self.assertLessEqual(len(shown), limit + len("…(truncated)"))
        index = lines[-1].replace("…(truncated)", "")
        self.assertTrue(index.startswith("Not shown (lookup --item ID): "), lines)
        rows = {line.split(" ")[1] for line in lines if line.startswith("[commitment] ")}
        listed = index.split(": ", 1)[1].split(" +")[0].split(", ")
        self.assertFalse(rows & set(listed))
        more = int(index.rsplit(" +", 1)[1].split(" ")[0]) if " +" in index else 0
        self.assertEqual(len(rows) + len(listed) + more, len(items))
        self.assertNotIn("Not shown", "\n".join(self.show(items[:3], limit)))

    def test_crowded_summary_ignores_prompt_words_found_on_many_rows(self):
        items = [{"id": "I%d" % n, "status": "commitment",
                  "text": ("Keep a printed copy for crew %d" if n % 3 == 0 else "Send the roster to crew %d") % n,
                  "quote": "Do it."} for n in range(40)]
        items[20] = {"id": "I20", "status": "rejected", "text": "Use the copper signs at the gate", "quote": "No."}
        self.assertEqual(self.show(items, 500, "ok, keep going"), self.show(items, 500))
        self.assertTrue(self.show(items, 500, "What about the copper signs?")[1].startswith("[rejected] I20 "))

    def test_crowded_summary_leads_with_what_the_prompt_is_about(self):
        colors = "red blue green white black brown gray pink teal gold".split()
        items = [{"id": "I%d" % n, "status": "commitment", "text": "Paint room %s" % color, "quote": "Use %s." % color}
                 for n, color in enumerate(colors)]
        items.append({"id": "J", "status": "commitment", "text": "Paint room ivory", "quote": "Use ivory.",
                      "replaces": ["I4"]})
        for prompt, first in (("Is brown still right?", "I5"), ("What about I3?", "I3"),
                              ("What did we decide about Paint room black?", "J")):
            lines = self.show(items, 130, prompt)
            self.assertTrue(lines[1].startswith("[commitment] %s " % first), (prompt, lines))
            self.assertEqual(len(lines), len(set(lines)))
        self.assertEqual(self.show(items, 130, "Thanks!"), self.show(items, 130))

    def test_crowded_summary_skips_an_oversize_item_with_a_trailing_scope(self):
        items = [
            {"id": "old", "text": "Notify the chair", "quote": "Tell the chair.", "status": "commitment"},
            {"id": "new", "text": "Publish the report", "quote": "Use a private preview.", "status": "commitment",
             "scope": "the " + ("invited reviewers and " * 15) + "nobody else"},
            {"id": "no", "text": "Public release", "quote": "No public release.", "status": "rejected"},
        ]
        out = "\n".join(self.show(items, 110))
        self.assertNotIn("Publish the report", out)
        self.assertIn("[rejected] no Public release", out)
        self.assertIn("[commitment] old Notify the chair", out)
        self.assertTrue(out.endswith("…(truncated)"))


if __name__ == "__main__":
    unittest.main()
