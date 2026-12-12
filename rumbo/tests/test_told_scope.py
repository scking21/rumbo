"""Synthetic process-level regressions for show and stop-gate disclosure markers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
OBJECTIVE = "Make the exhibit plan."
FIRST = "Posters cost $350 and $200. The limit is $500. The alternative is $300 and $250."
SECOND = "Postcards cost $350 and $200. The limit is $500. The alternative is $300 and $250."
DATE = "Print on March 20 for a March 12 event."
DISCLOSE = "The $550 total exceeds the $500 limit."
BOTH = DISCLOSE + "\nMarch 20 comes after March 12."
SILENT = "Here are the layout notes."


def sample():
    return {
        "version": 1,
        "objective": {"text": "Exhibit", "quote": OBJECTIVE},
        "items": [
            {"id": "I1", "text": "Posters", "quote": FIRST, "status": "commitment", "scope": "East"},
            {"id": "I2", "text": "Postcards", "quote": SECOND, "status": "commitment"},
            {"id": "I3", "text": "Deadline", "quote": DATE, "status": "commitment"},
        ],
        "checks": [{"id": "C1", "kind": "within_budget", "amounts": [350, 200],
                    "total_cap": 500, "refs": ["I1"]}],
    }


class ToldScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "A" / "record.json"
        self.state = self.root / "state"
        self.state.mkdir(mode=0o700)
        self.doc = sample()
        self.transcript = self.root / "transcript.jsonl"
        lines = [json.dumps({"type": "user", "origin": {"kind": "human"},
                             "message": {"role": "user", "content": t}})
                 for t in (OBJECTIVE, FIRST, SECOND, DATE, "Make the festival plan.")]
        self.transcript.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.save()

    def save(self):
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")

    def call(self, command, reply=SILENT, session="s", chained=False):
        payload = {"session_id": session, "stop_hook_active": chained, "prompt": "Next",
                   "last_assistant_message": reply,
                   "transcript_path": str(self.transcript)}
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), command, "--record", str(self.path)],
                              input=json.dumps(payload), text=True, capture_output=True, timeout=10,
                              env=dict(os.environ, RUMBO_STATE_DIR=str(self.state)))
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        self.assertNotIn("GATE_ERROR", proc.stdout)
        self.assertNotIn("record invalid", proc.stdout)
        if command == "show":
            return proc.stdout
        return json.loads(proc.stdout)["reason"] if proc.stdout.strip() else ""

    def tell(self, reply=DISCLOSE):
        self.assertEqual(self.call("stop-gate", reply), "")

    def unchanged(self):
        self.assertIn("Already told the user", self.call("show"))
        self.assertEqual(self.call("stop-gate"), "")

    def owed(self, check="C1", reply=SILENT, still_open=False):
        summary = self.call("show")
        reason = self.call("stop-gate", reply)
        open_part, _, old = summary.partition("Already told the user")
        with self.subTest(hook="show"):
            self.assertIn("CONFLICT " + check + ":", open_part)
            self.assertNotIn("CONFLICT " + check + ":", old)
            if still_open:
                self.assertIn("CONFLICT C2:", old)
        with self.subTest(hook="stop"):
            self.assertIn(check + ": FAIL", reason)
            self.assertNotIn("C2: FAIL", reason)
            self.assertNotIn("UNVERIFIED", reason)

    def two(self):
        self.doc["checks"].append({"id": "C2", "kind": "before", "first": "03-20",
                                   "second": "03-12", "refs": ["I3"]})
        self.save()
        self.tell(BOTH)

    def test_same_session_other_record_does_not_inherit(self):
        self.tell()
        original = self.path
        self.path = self.root / "B" / "record.json"
        self.save()
        self.owed()
        self.path = original
        self.unchanged()

    def test_same_canonical_record_and_distinct_session(self):
        self.tell()
        alias = self.root / "alias"
        try:
            alias.symlink_to(self.path.parent, target_is_directory=True)
        except OSError:
            self.skipTest("directory links unavailable")
        self.path = alias / self.path.name
        self.unchanged()
        self.assertIn("C1: FAIL", self.call("stop-gate", session="other"))

    def test_changed_ref_same_amounts_does_not_allow_short_status(self):
        self.tell()
        self.doc["checks"][0]["refs"] = ["I2"]
        self.save()
        self.owed(reply="The budget is still over.")

    def test_changed_source_text_same_id_same_quote(self):
        self.tell()
        self.doc["items"][0]["text"] = "Postcards"
        self.save()
        self.owed()

    def test_changed_quote_same_item(self):
        self.tell()
        self.doc["items"][0]["quote"] = SECOND
        self.save()
        self.owed()

    def test_changed_source_scope(self):
        self.tell()
        self.doc["items"][0]["scope"] = "West"
        self.save()
        self.owed()

    def test_changed_objective(self):
        self.tell()
        self.doc["objective"]["text"] = "Festival"
        self.save()
        self.owed()

    def test_fallback_uses_active_items(self):
        del self.doc["checks"][0]["refs"]
        self.save()
        self.tell()
        self.doc["items"][1]["status"] = "done"
        self.save()
        self.owed()

    def test_unreferenced_edit_and_equivalent_refs_stay_told(self):
        self.tell()
        self.doc["items"][1]["text"] = "Envelopes"
        self.doc["checks"][0]["refs"] = ["I1", "I1"]
        self.save()
        self.unchanged()

    def test_same_subject_replacement_keeps_disclosure(self):
        self.tell()
        self.doc["checks"].append(dict(self.doc["checks"][0], id="C4", replaces=["C1"]))
        self.save()
        self.unchanged()
        self.assertIn("CONFLICT C4:", self.call("show"))

    def test_different_subject_replacement(self):
        self.tell()
        self.doc["checks"].append(dict(self.doc["checks"][0], id="C4", replaces=["C1"], refs=["I2"]))
        self.save()
        self.owed("C4")

    def test_same_total_different_plan_is_owed(self):
        self.tell()
        self.doc["checks"][0]["amounts"] = [300, 250]
        self.save()
        self.owed()

    def test_resolved_then_back_while_other_conflict_stays(self):
        self.two()
        self.doc["checks"][0]["amounts"] = [350]
        self.save()
        self.assertEqual(self.call("stop-gate"), "")
        self.doc["checks"][0]["amounts"] = [350, 200]
        self.save()
        self.owed(still_open=True)

    def test_resolution_seen_only_by_show(self):
        self.two()
        self.doc["checks"][0]["amounts"] = [350]
        self.save()
        self.assertNotIn("CONFLICT C1:", self.call("show"))
        self.doc["checks"][0]["amounts"] = [350, 200]
        self.save()
        self.owed(still_open=True)

    def test_changed_then_original_cannot_resurrect(self):
        self.tell()
        self.doc["checks"][0]["amounts"] = [300, 250]
        self.save()
        self.tell()
        self.doc["checks"][0]["amounts"] = [350, 200]
        self.save()
        self.owed()

    def test_unscoped_legacy_marker_must_not_hide_conflicts(self):
        self.tell()
        path, = self.state.glob("*.told")
        old = json.loads(path.read_text(encoding="utf-8"))
        labels = [x for x in old["C1"] if isinstance(x, str) and x.startswith("conflict ")]
        self.assertTrue(labels)
        path.write_text(json.dumps({"C1": labels}), encoding="utf-8")
        self.owed()

    def test_copied_marker_cannot_cross_record_path(self):
        self.tell()
        original, = self.state.glob("*.told")
        stale = original.read_bytes()
        self.path = self.root / "B" / "record.json"
        self.save()
        self.tell()
        target = next((p for p in self.state.glob("*.told") if p != original), original)
        target.write_bytes(stale)
        self.owed()

    def test_marker_avoids_record_or_source_plaintext(self):
        self.tell()
        path, = self.state.glob("*.told")
        raw = path.read_text(encoding="utf-8")
        self.assertNotIn(str(self.path), raw)
        self.assertNotIn("Posters", raw)
        self.assertNotIn(OBJECTIVE, raw)

    def test_same_total_after_previous_block_gets_full_prompt(self):
        self.assertIn("C1: FAIL", self.call("stop-gate"))
        self.tell()
        self.doc["checks"][0]["amounts"] = [300, 250]
        self.save()
        self.owed()

    def test_subject_change_after_spent_blocks(self):
        for _ in range(3):
            self.assertTrue(self.call("stop-gate"))
        self.assertFalse(self.call("stop-gate"))
        self.tell()
        self.doc["checks"][0]["refs"] = ["I2"]
        self.save()
        self.assertFalse(self.call("stop-gate", chained=True))
        self.owed()
        self.assertFalse(self.call("stop-gate"))

    def test_resolution_seen_by_show_after_spent_blocks(self):
        self.doc["checks"].append({"id": "C2", "kind": "before", "first": "03-20",
                                   "second": "03-12", "refs": ["I3"]})
        self.save()
        for _ in range(3):
            self.assertTrue(self.call("stop-gate"))
        self.tell(BOTH)
        self.doc["checks"][0]["amounts"] = [350]
        self.save()
        self.assertNotIn("CONFLICT C1:", self.call("show"))
        self.doc["checks"][0]["amounts"] = [350, 200]
        self.save()
        self.owed(still_open=True)
        self.assertFalse(self.call("stop-gate"))

    def test_direct_stop_with_identical_source_words_but_new_item_id(self):
        self.tell()
        self.doc["items"].append(dict(self.doc["items"][0], id="I9"))
        self.doc["checks"][0]["refs"] = ["I9"]
        self.save()
        self.assertIn("C1: FAIL", self.call("stop-gate"))

    def test_equivalent_transitive_replacement_and_inactive_edit(self):
        del self.doc["checks"][0]["refs"]
        self.doc["items"][1]["status"] = "done"
        self.save()
        self.tell()
        self.doc["items"][1]["text"] = "Archive"
        for prev, nxt in (("C1", "C5"), ("C5", "C7")):
            self.doc["checks"].append(dict(self.doc["checks"][0], id=nxt, replaces=[prev]))
        self.save()
        self.unchanged()
        self.assertIn("CONFLICT C7:", self.call("show"))

    def test_unrecognized_scope_does_not_suppress(self):
        self.tell()
        path, = self.state.glob("*.told")
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["C1"] = [s for s in raw["C1"] if s.startswith("conflict ")] + ["scope:future:example"]
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.owed()

    def test_changed_check_label_with_same_total(self):
        self.tell()
        self.doc["checks"][0]["label"] = "Stationery"
        self.save()
        self.owed()

    def test_item_source_pointer_changes(self):
        self.doc["items"][0]["ref"] = "brief-a"
        self.save()
        self.tell()
        self.doc["items"][0]["ref"] = "brief-b"
        self.save()
        self.owed()

    def test_replacement_chain_crossing_a_resolved_plan(self):
        self.tell()
        first = self.doc["checks"][0]
        self.doc["checks"].extend([dict(first, id="C4", replaces=["C1"], amounts=[350]),
                                   dict(first, id="C5", replaces=["C4"])])
        self.save()
        self.owed("C5")

    def test_replacement_chain_crossing_another_subject(self):
        self.tell()
        first = self.doc["checks"][0]
        self.doc["checks"].extend([dict(first, id="C4", replaces=["C1"], refs=["I2"]),
                                   dict(first, id="C5", replaces=["C4"])])
        self.save()
        self.owed("C5")

    def test_empty_selection_ignores_item_changes(self):
        self.doc["objective"]["quote"] = FIRST
        self.doc["checks"][0]["refs"] = []
        self.save()
        self.tell()
        self.doc["items"][0]["text"] = "New label"
        self.save()
        self.unchanged()

    def test_ambiguous_scope_pair_is_not_proof(self):
        self.tell()
        path, = self.state.glob("*.told")
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["C1"].append("scope:future:ambiguous")
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.owed()


if __name__ == "__main__":
    unittest.main()
