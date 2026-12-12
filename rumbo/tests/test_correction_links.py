"""Check the explicit, read-only retrieval paths in isolation."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


READER = Path(__file__).resolve().parents[1] / 'scripts' / 'record.py'
SOURCE = 'Publish the Lake bulletin.'
NEARBY = 'Hold the Lake bulletin until the editor signs off.'


class ReviewLinks(unittest.TestCase):
    def inspect(self, turns, quotes=(SOURCE,), *, trace=False, links=True):
        doc = dict(version=1, objective=dict(text='Plan', quote='Plan.'),
                   items=[dict(id='item' + str(i), status='authorized', text=s, quote=s)
                          for i, s in enumerate(quotes)], checks=[])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'record.json'
            path.write_text(json.dumps(doc))
            before = path.read_bytes(), path.stat().st_mtime_ns
            cmd = [sys.executable, '-I', '-S', str(READER), 'corrections', '--record', str(path)]
            if trace:
                cmd.append('--trace')
            if links:
                cmd.append('--review-links')
            result = subprocess.run(cmd, cwd=tmp, input=json.dumps(turns), capture_output=True,
                                    text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)
            self.assertEqual(list(Path(tmp).iterdir()), [path])
        data = json.loads(result.stdout)
        self.assertFalse(data['verified_provenance'])
        self.assertFalse(data['record_changed'])
        self.assertEqual('trace' in data, trace)
        self.assertEqual('review_links' in data, links)
        return data

    def test_offsets_refer_to_the_original_turn_and_do_not_change_warnings(self):
        text = 'Río 🌐. ' + NEARBY
        for trace in (False, True):
            turns = [SOURCE, text]
            data = self.inspect(turns, trace=trace)
            self.assertEqual(data.pop('review_links'), [
                dict(item_id='item0', source_turn=1, turn=2, cue='Hold',
                     start=text.index('Hold'), terms=['bulletin', 'lake'])])
            self.assertEqual(data.pop('omitted_review_links'), 0)
            self.assertFalse(data['pending'])
            self.assertEqual(data, self.inspect(turns, trace=trace, links=False))

    def test_only_after_source_or_last_renewal_and_never_in_place_of_an_alert(self):
        for turns in ([NEARBY], [NEARBY, SOURCE], [SOURCE, 'Cancel the Lake bulletin.', NEARBY],
                      [SOURCE, NEARBY, 'Cancel the Lake bulletin.', SOURCE]):
            self.assertEqual(self.inspect(turns)['review_links'], [])
        turns = [SOURCE, 'Cancel the Lake bulletin.', SOURCE, NEARBY]
        link, = self.inspect(turns)['review_links']
        self.assertEqual((link['source_turn'], link['turn']), (1, 4))

    def test_questions_quotations_and_different_speakers(self):
        for text in ('Would you pause the Lake bulletin?', 'She said “Pause the Lake bulletin.”',
                     'Pause the Lake bulletin if the editor agrees.', 'Don’t pause the Lake bulletin.',
                     'I am not asking you to pause the Lake bulletin.', 'I cannot publish the Lake bulletin.',
                     'The release notes for the Lake bulletin are ready.'):
            with self.subTest(text=text):
                self.assertFalse(self.inspect([SOURCE, text])['review_links'])

    def test_clauses_do_not_assign_one_instruction_to_every_item(self):
        other = 'Print the South map.'
        message = 'Hold the Lake bulletin, but keep the South map.'
        link, = self.inspect([SOURCE, other, message], [SOURCE, other])['review_links']
        self.assertEqual(link['item_id'], 'item0')
        shared = 'Pause the Lake bulletin and the South map.'
        self.assertFalse(self.inspect([SOURCE, other, shared], [SOURCE, other])['review_links'])
        # The other item's quote is missing. Its title still makes the phrase ambiguous.
        sibling = 'Publish the Lake bulletin draft.'
        self.assertFalse(self.inspect([SOURCE, NEARBY], [SOURCE, sibling])['review_links'])

    def test_keep_twenty_latest_and_count_the_rest(self):
        data = self.inspect([SOURCE] + [NEARBY + ' ' + NEARBY] * 23)
        self.assertEqual([r['turn'] for r in data['review_links']], list(range(5, 25)))
        self.assertEqual(data['omitted_review_links'], 3)
