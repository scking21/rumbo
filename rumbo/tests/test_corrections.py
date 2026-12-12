"""Explicit user-turn advisory. These tests never pass a session or hook input."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'record.py'
PUBLISH = 'Publish the Lake bulletin.'
CANCEL = 'Cancel the Lake bulletin.'
GO = 'Go ahead and publish the Lake bulletin.'


def decision(name='bulletin', quote=PUBLISH, status='authorized', **extra):
    return dict(id=name, text=quote, quote=quote, status=status, **extra)


class Corrections(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.record = Path(tmp.name) / 'project file.json'

    def request(self, turns, items=None, checks=None, trace=True, error=False):
        doc = dict(version=1, objective=dict(text='Plan', quote='Plan the event.'),
                   items=items or [decision()], checks=checks or [])
        before = json.dumps(doc).encode()
        self.record.write_bytes(before)
        stamp = self.record.stat().st_mtime_ns
        result = subprocess.run([sys.executable, '-I', '-S', str(SCRIPT), 'corrections',
                                 '--record', str(self.record)] + (['--trace'] if trace else []),
                                input=turns if error else json.dumps(turns), capture_output=True,
                                text=True, cwd=self.record.parent, timeout=10)
        self.assertEqual((self.record.read_bytes(), self.record.stat().st_mtime_ns), (before, stamp))
        self.assertEqual(list(self.record.parent.iterdir()), [self.record])
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertIn('Cannot check corrections', result.stderr)
            self.assertFalse(result.stdout)
            return
        report = json.loads(result.stdout)
        self.assertIs(report['verified_provenance'], False)
        self.assertIs(report['record_changed'], False)
        self.assertEqual('trace' in report, trace)
        self.assertEqual('mentions' in report, trace)
        return report

    def test_trace_is_opt_in_and_points_to_the_latest_matching_turn(self):
        turns = ['Unrelated.', PUBLISH, CANCEL, GO, 'I revoke approval to publish the Lake bulletin.']
        result = self.request(turns)
        self.assertEqual(result.pop('trace'), [dict(item_id='bulletin', status='review', source_turn=2, change_turn=5)])
        self.assertEqual(result.pop('mentions'), [dict(item_id='bulletin', turns=[3, 4, 5])])
        self.assertEqual(result, self.request(turns, trace=False))
        self.assertEqual(result['pending'][0]['later_named_correction'], turns[-1].rstrip('.'))

    def test_original_quote_and_order_are_required(self):
        self.assertEqual(self.request([CANCEL])['trace'], [dict(item_id='bulletin', status='quote_missing')])
        self.assertEqual(self.request([CANCEL, PUBLISH])['trace'],
                         [dict(item_id='bulletin', status='no_named_change', source_turn=2)])
        self.assertEqual(self.request([PUBLISH + ' ' + CANCEL])['trace'],
                         [dict(item_id='bulletin', status='review', source_turn=1, change_turn=1)])

    def test_lists_and_matching_excerpts(self):
        items = [decision(), decision('guide', 'Print the Lake guide.'), decision('map', 'Print the Lake map.')]
        msg = 'Cancel these projects:\n- Lake bulletin\n- Lake map'
        result = self.request([item['quote'] for item in items]+[msg], items)
        self.assertEqual([r['item_id'] for r in result['pending']], ['bulletin', 'map'])
        self.assertEqual([r['later_named_correction'] for r in result['pending']], msg.splitlines()[1:])

    def test_qualified_or_quoted_followup_never_closes_a_warning(self):
        for renewal in (GO + ' Only if I approve.', 'The old text:\n' + GO,
                        'For reviewers only:\n' + GO, GO + ' Actually, do not do that.',
                        'Restore the Lake bulletin.', 'I will publish the Lake bulletin.',
                        'Go ahead and publish the Lake bulletin in the test project.'):
            with self.subTest(renewal=renewal):
                self.assertEqual(self.request([PUBLISH, CANCEL, renewal])['trace'],
                                 [dict(item_id='bulletin', status='review', source_turn=1, change_turn=2)])

    def test_unchanged_instruction_can_resolve_but_context_cannot_be_lost(self):
        for later in (PUBLISH, GO, 'I now reapprove publication of the Lake bulletin.'):
            result = self.request([PUBLISH, CANCEL, later])
            self.assertEqual(result['trace'], [dict(item_id='bulletin', status='reaffirmed', source_turn=1, change_turn=3)])
            self.assertFalse(result['pending'])
        self.assertTrue(self.request(['For the public site only: ' + PUBLISH, CANCEL, GO])['pending'])

    def test_do_not_confuse_the_speaker_or_strip_identifiers_and_units(self):
        for original, later, status in (
            ('I will publish the Lake bulletin.', "We'll publish the Lake bulletin.", 'commitment'),
            ('Publish the Lake bulletin A/B.', 'Go ahead and publish the Lake bulletin A-B.', 'authorized'),
            ('Set the Lake bulletin discount to $10.', 'Go ahead and set the Lake bulletin discount to 10%.', 'authorized'),
        ):
            with self.subTest(later=later):
                self.assertTrue(self.request([original, CANCEL, later], [decision(quote=original, status=status)])['pending'])
        personal = "I'll publish the Lake bulletin."
        refusal = "I won't publish the Lake bulletin."
        self.assertFalse(self.request([PUBLISH, refusal])['pending'])
        self.assertTrue(self.request([personal, refusal], [decision(quote=personal, status='commitment')])['pending'])

    def test_questions_examples_conditions_and_negations(self):
        for msg in ('Do not cancel the Lake bulletin.', 'Do not publish the Lake bulletin?',
                    'Example: “Cancel the Lake bulletin.”', 'Old instructions:\n' + CANCEL,
                    'Do not publish the Lake bulletin\nif legal objects.', CANCEL + ' Only if I ask.'):
            with self.subTest(msg=msg):
                self.assertFalse(self.request([PUBLISH, msg])['pending'])

    def test_dotted_versions_remain_distinct(self):
        items = [decision('a', 'Publish Lake 2.1 notes.'), decision('b', 'Publish Lake 2.10 notes.')]
        result = self.request([i['quote'] for i in items]+['Cancel Lake 2.10 notes.'], items)
        self.assertEqual([r['item_id'] for r in result['pending']], ['b'])

    def test_repeating_a_negative_decision_is_not_a_withdrawal(self):
        for quote in ("I won't publish the Lake bulletin.", "Do not publish the Lake bulletin.",
                      "Do not use the Lake bulletin.", CANCEL, "Drop the Lake bulletin."):
            with self.subTest(quote=quote):
                report = self.request([quote, quote], [decision(quote=quote, status='commitment')])
                self.assertEqual(report['trace'], [dict(item_id='bulletin', status='no_named_change', source_turn=1)])
                self.assertFalse(report['pending'])

    def test_a_separate_question_does_not_hide_a_withdrawal(self):
        for message in (CANCEL + ' Can you send a receipt?', 'Do not publish the Lake bulletin. Is that clear?'):
            self.assertTrue(self.request([PUBLISH, message])['pending'])
        for msg in ('Cancel the Lake bulletin?', 'Do not publish the Lake bulletin?',
                    'Should I write this? Cancel the Lake bulletin.', 'Can you explain?\\n- Cancel the Lake bulletin.'):
            self.assertFalse(self.request([PUBLISH, msg])['pending'])
        self.assertTrue(self.request([PUBLISH, CANCEL, GO, 'Only if Finance agrees.'])['pending'])
        title = 'Book Dr. Vale.'
        self.assertFalse(self.request([title, 'Cancel Dr. Vale?'], [decision(quote=title)])['pending'])

    def test_mentions_are_selective_and_do_not_decide_anything(self):
        items = [decision('a', 'Publish Lake 2.1 notes.'), decision('b', 'Publish Lake 2.10 notes.')]
        turns = [i['quote'] for i in items] + ['Publish Lake content?', 'Would you cancel Lake 2.1 notes?',
                                               'The Lake 2.10 notes are in the index.']
        report = self.request(turns, items)
        self.assertEqual(report['mentions'], [dict(item_id='a', turns=[4]), dict(item_id='b', turns=[5])])
        self.assertFalse(report['pending'])
        self.assertEqual([r['status'] for r in report['trace']], ['no_named_change'] * 2)

    def test_numbered_list_and_passive_changes(self):
        items = [decision(), decision('lake', 'Reserve the Lake room.'), decision('park', 'Book the Park room.')]
        turns = [i['quote'] for i in items] + [
            'Withdraw these approvals:\n1. Publish the Lake bulletin\n2. Book the Park room',
            'The Lake room reservation is called off.']
        self.assertEqual([r['change_turn'] for r in self.request(turns, items)['trace']], [4, 5, 4])

    def test_only_current_decisions_and_rejections_dropping_checks(self):
        rejected = 'Do not use the Lake bulletin.'
        old = 'Publish the Lake bulletin on March 20 before the March 12 event.'
        items = [decision(quote=old), decision('stop', rejected, 'rejected', replaces=['bulletin']),
                 decision('other', 'Skip the map.', 'rejected'), decision('maybe', 'Maybe print it.', 'uncertain')]
        turns = [old, rejected, 'Restore the Lake bulletin.']
        self.assertEqual(self.request(turns, items)['trace'], [])
        check = dict(id='dates', kind='before', first='03-20', second='03-12', refs=['bulletin'], dropped_by='stop')
        result = self.request(turns, items, [check])
        self.assertEqual(result['trace'], [dict(item_id='stop', status='review', source_turn=2, change_turn=3)])
        self.assertFalse(self.request(turns + [rejected], items, [check])['pending'])

    def test_bad_or_oversize_input_is_an_error(self):
        for value in ('{', 'null', '[]', '[42]', '[" "]', json.dumps(['x'] * 129),
                      json.dumps(['x' * 20001]), ' ' * 65536 + '[]'):
            with self.subTest(length=len(value)):
                self.request(value, error=True)
