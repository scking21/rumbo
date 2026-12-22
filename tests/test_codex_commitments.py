"""Local packaging/CLI checks, not evidence of installed Codex execution."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from scripts.package_release import build_local, build_submission, build_review_draft, GATES

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('RUMBO_LOG', '0')  # hook runs here stay out of the user's own activity log

class CodexCommitmentsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='codex commitments ')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        archive = self.base/'local.zip'
        build_local(ROOT, archive)
        with zipfile.ZipFile(archive) as z:
            z.extractall(self.base/'unpacked')
        self.plugin = self.base/'unpacked/rumbo'
        self.record = self.base/'project space/.rumbo/record.json'
    def run_cli(self, *args, input=None):
        return subprocess.run([sys.executable, '-I', '-S', str(self.plugin/'scripts/commitments.py'), *args], input=input, text=True, capture_output=True, cwd=self.base, timeout=10)

    def test_local_schedule_uses_packaged_engine(self):
        self.record.parent.mkdir(parents=True)
        for days, expected_rc, finish in [(2, 0, '2027-10-12'), (5, 1, '2027-10-15')]:
            quote = f'Start October 11, 2027. Build takes {days} workdays. Finish before October 14, 2027.'
            doc = dict(version=1, objective=dict(text='Build', quote=quote),
                       items=[dict(id='I1', text='Dates', quote=quote, status='commitment')],
                       checks=[dict(id='C1', kind='finishes_by', label='build', start='2027-10-11',
                                    due='2027-10-14', rule='before', refs=['I1'],
                                    tasks=[dict(id='build', workdays=days)])])
            self.record.write_text(json.dumps(doc))
            for command in ('check', 'show'):
                args = [command, '--record', str(self.record)]
                canonical = subprocess.run([sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'), *args],
                                           input='', text=True, capture_output=True, cwd=self.base, timeout=10)
                bundled = self.run_cli(*args, input='')
                self.assertEqual((bundled.returncode, bundled.stdout, bundled.stderr),
                                 (canonical.returncode, canonical.stdout, canonical.stderr))
                if command == 'check':
                    self.assertEqual(bundled.returncode, expected_rc)
                    self.assertIn(finish, bundled.stdout)
        (self.plugin/'rumbo/schedule.py').unlink()
        missing = self.run_cli('check', '--record', str(self.record))
        self.assertEqual(missing.returncode, 1)
        self.assertIn('ENGINE_MISSING', missing.stdout)

    def test_explain_matches_canonical_output_and_reviews_only_on_request(self):
        self.record.parent.mkdir(parents=True)
        record = dict(version=1, objective=dict(text='Workshop', quote='$50 and $250. 3 seats.'),
                      items=[], checks=[dict(id='B', kind='within_budget',
                                            amounts=[dict(unit=50, quantity=3)], total_cap=250)])
        self.record.write_text(json.dumps(record))
        before = self.record.read_bytes()
        for option, expected in [([], 0), (['--review-roles'], 1)]:
            args = ['explain', '--record', str(self.record), *option]
            bundled = self.run_cli(*args)
            canonical = subprocess.run([sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'), *args],
                                       text=True, capture_output=True, timeout=10)
            self.assertEqual((bundled.returncode, canonical.returncode), (expected, expected))
            self.assertEqual(bundled.stdout, canonical.stdout)
            row = json.loads(bundled.stdout)['checks'][0]
            self.assertEqual(row['lines'][0]['capacity']['maximum_whole_quantity'], '5')
            self.assertEqual(row['status'], 'REVIEW' if option else 'PASS')
        self.assertEqual(self.record.read_bytes(), before)

    def test_swapped_budget_reopens_a_verified_handoff(self):
        self.record.parent.mkdir(parents=True)
        record = dict(version=1, objective=dict(text='Book', quote='Venue costs $900. Budget $100.'),
                      items=[], target='Venue plan', checks=[dict(id='B', kind='within_budget',
                                                                  amounts=[100], total_cap=900)],
                      outcomes=[dict(id='plan', text='Plan', owner='agent', acceptance='Fits budget',
                                     status='verified', evidence='Recorded quote', required_checks=['B'])])
        self.record.write_text(json.dumps(record))
        result = self.run_cli('handoff', '--record', str(self.record), '--root', str(self.record.parents[1]))
        self.assertEqual(result.returncode, 1, result.stderr)
        outcome = json.loads(result.stdout)['outcomes'][0]
        self.assertNotEqual(outcome['effective_status'], 'verified')
        self.assertIn('total_cap', result.stdout)

    def test_review_roles_matches_both_readers_through_pinned_and_streamed_receipts(self):
        import hashlib
        self.record.parent.mkdir(parents=True)
        doc = dict(version=1, objective=dict(text='Book', quote='$50 and $250. 3 seats.'),
                   items=[], target='Workshop', checks=[dict(id='B', kind='within_budget',
                      amounts=[dict(unit=50, quantity=3)], total_cap=250)],
                   outcomes=[dict(id='plan', text='Plan', owner='agent', acceptance='Fits budget',
                                  status='verified', evidence='Recorded quote', required_checks=['B'])])
        self.record.write_text(json.dumps(doc))
        raw = self.record.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        args = ['handoff', '--root', str(self.record.parents[1]), '--record', str(self.record)]
        self.assertEqual(self.run_cli(*args).returncode, 0)
        args += ['--review-roles', '--receipt-for', 'plan']
        pinned = [*args, '--reviewed-record-sha256', digest]
        bundled = self.run_cli(*pinned)
        canonical = subprocess.run([sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'), *pinned],
                                   text=True, capture_output=True, timeout=10)
        self.assertEqual((bundled.returncode, canonical.returncode), (1, 1))
        self.assertEqual(bundled.stdout, canonical.stdout)
        receipt = json.loads(bundled.stdout)
        self.assertEqual(receipt['status'], 'CONTINUE')
        self.assertEqual(receipt['outcome']['required_checks'][0]['state'], 'review')
        stream = self.run_cli(*args, '--stream', input='\n'.join([digest, '0' * 64, digest]))
        rows = [json.loads(line) for line in stream.stdout.splitlines()]
        self.assertEqual(stream.returncode, 2)
        self.assertEqual([row['exit_code'] for row in rows], [1, 2, 1])
        self.assertIn('HANDOFF_RECORD_CHANGED', rows[1]['errors'][0])
        self.assertEqual((rows[0]['report'], rows[2]['report']), (receipt, receipt))
        self.assertEqual(self.record.read_bytes(), raw)

    def test_quantity_review_can_be_used_alone_or_with_price_review(self):
        self.record.parent.mkdir(parents=True)
        plan = dict(version=1, objective=dict(text='Event', quote=(
            'Rates $20 and $90. Groups of 10 and 2. Total budget $500.')),
            items=[], target='Event',
            checks=[dict(id='B', kind='within_budget', total_cap=500,
                         amounts=[dict(unit=20, quantity=10), dict(unit=90, quantity=2)])],
            outcomes=[dict(id='event', text='Cost', owner='planner', status='verified',
                           acceptance='Fits budget', evidence='Original quote', required_checks=['B'])])
        raw = json.dumps(plan).encode()
        self.record.write_bytes(raw)
        args = ['--record', str(self.record), '--review-pairings']
        explain = self.run_cli('explain', *args)
        self.assertEqual(explain.returncode, 1, explain.stderr)
        row, = json.loads(explain.stdout)['checks']
        self.assertEqual(row['status'], 'REVIEW')
        self.assertEqual(row['quantity_pairings']['maximum']['total'], '940')
        self.assertEqual(row['quantity_pairings']['maximum']['quantity_from'], [1, 0])
        args += ['--root', str(self.record.parents[1])]
        for options in ([], ['--review-roles']):
            cmd = ['handoff', *args, *options, '--receipt-for', 'event']
            result = self.run_cli(*cmd)
            original = subprocess.run([sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'), *cmd],
                                      text=True, capture_output=True, timeout=8)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual((result.returncode, result.stdout), (original.returncode, original.stdout))
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt['status'], 'CONTINUE')
            self.assertEqual(receipt['outcome']['required_checks'][0]['state'], 'review')
            self.assertIn('--review-pairings', receipt['outcome']['next_action'])
            self.assertEqual('--review-roles' in receipt['outcome']['next_action'], bool(options))
        dispatch = self.run_cli('delivery-gate', *args, '--stage', 'dispatch')
        self.assertEqual(dispatch.returncode, 2)
        self.assertEqual(json.loads(dispatch.stdout)['status'], 'HOLD')
        self.assertEqual(self.record.read_bytes(), raw)

    def test_review_roles_holds_external_delivery_despite_matching_proof(self):
        import hashlib

        def save(path, value):
            path.write_text(json.dumps(value))
            return hashlib.sha256(path.read_bytes()).hexdigest()

        self.record.parent.mkdir(parents=True)
        root = self.record.parents[1]
        artifact = root/'plan.txt'
        artifact.write_text('Synthetic itinerary')
        binding = dict(path=artifact.name, sha256=hashlib.sha256(artifact.read_bytes()).hexdigest())
        save(self.record, dict(version=1, objective=dict(text='Book', quote='$10 and $100.'),
                              items=[], target='Itinerary', checks=[dict(id='B', kind='within_budget',
                                                                    amounts=[10], total_cap=100)],
                              outcomes=[dict(id='plan', text='Plan', owner='agent', acceptance='Fits budget',
                                             status='verified', evidence='Read plan', artifacts=[binding],
                                             required_checks=['B'])]))
        scope = save(self.record.parent/'delivery-scope.json', dict(
            version=1, approval_id='fixture', required={'plan': 'local-file'}, forbidden=[]))
        save(self.record.parent/'delivery-scope-pin.json', dict(approval_id='fixture', sha256=scope))
        anchor = dict(version=1, approval_id='fixture', approval_sha256=scope)
        item = dict(binding, outcome='plan', surface='local-file')
        proposal, proof = self.base/'plan.json', self.base/'proof.json'
        save(proposal, dict(anchor, deliverables=[item]))
        digest = save(proof, dict(anchor, observations=[dict(item, purpose='delivery', passed=True, observed=True)]))
        common = ['delivery-gate', '--root', str(root), '--record', str(self.record)]
        args = [*common, '--stage', 'external-delivery', '--approved-scope-sha256', scope,
                '--delivery-plan', str(proposal), '--delivery-proof', str(proof), '--delivery-proof-sha256', digest]
        regular = self.run_cli(*args)
        self.assertEqual(regular.returncode, 0, regular.stdout + regular.stderr)
        self.assertEqual(json.loads(regular.stdout)['delivery_gate']['status'], 'PASS')
        strict = self.run_cli(*args, '--review-roles')
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
        report = json.loads(strict.stdout)
        self.assertEqual((report['status'], report['delivery_gate']['status']), ('CONTINUE', 'HOLD'))
        self.assertEqual(report['outcomes'][0]['required_checks'][0]['state'], 'review')
        dispatch = self.run_cli(*common, '--stage', 'dispatch', '--review-roles')
        self.assertEqual(dispatch.returncode, 2)
        self.assertIn('does not read the record', json.loads(dispatch.stdout)['detail'])

        # The same correctly pinned proof cannot override a budget whose
        # outcome changes when the quantities are assigned to different rates.
        paired = json.loads(self.record.read_text())
        paired['objective']['quote'] = ('Tickets cost $20 each for 2 people. '
                                        'Passes cost $90 each for 10 people. Total budget $500.')
        paired['checks'][0].update(total_cap=500, amounts=[
            dict(unit=20, quantity=10), dict(unit=90, quantity=2)])
        pin = save(self.record, paired)
        cmd = [*args, '--reviewed-record-sha256', pin]
        accepted = self.run_cli(*cmd)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        for options in (['--review-pairings'], ['--review-pairings', '--review-roles']):
            result = self.run_cli(*cmd, *options)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual((report['status'], report['delivery_gate']['status']), ('CONTINUE', 'HOLD'))
            self.assertIn('--review-pairings', report['outcomes'][0]['next_action'])
        self.assertEqual(hashlib.sha256(self.record.read_bytes()).hexdigest(), pin)

    def test_price_that_also_defines_the_budget_keeps_a_verified_handoff(self):
        self.record.parent.mkdir(parents=True)
        check = dict(id='B', kind='within_budget', amounts=[200], total_cap=600)
        outcome = dict(id='plan', text='Plan', owner='agent', acceptance='Fits budget',
                       status='verified', evidence='Recorded quote', required_checks=['B'])
        for quote in ('The food budget is capped at $200. The total budget matches the quoted price of $600.',
                      'Food can cost up to $200. Our total budget equals the package price $600.',
                      'Food can cost up to $200. The $600 package price is our total budget.'):
            record = dict(version=1, objective=dict(text='Plan', quote=quote), items=[],
                          target='Event', checks=[check], outcomes=[outcome])
            self.record.write_text(json.dumps(record))
            check_result = self.run_cli('check', '--record', str(self.record))
            self.assertEqual(check_result.returncode, 0, check_result.stdout)
            result = self.run_cli('handoff', '--record', str(self.record), '--root', str(self.record.parents[1]))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)['outcomes'][0]['effective_status'], 'verified')

    def test_qualified_price_and_explicit_budget_equivalence_in_packaged_handoff(self):
        self.record.parent.mkdir(parents=True)
        check = dict(id='B', kind='within_budget', amounts=[120], total_cap=480)
        outcome = dict(id='plan', text='Plan', owner='agent', acceptance='Fits budget',
                       status='verified', evidence='Original quote', required_checks=['B'])
        for quote, expected in [
            ('Our $120 budget for repairs falls short. The repairs cost $480 altogether.', 'CONTINUE'),
            ('We allocated $120 to repairs. Our total budget is the $480 bid.', 'COMPLETE'),
            ('We allocated $120 to repairs. The invoice of $480 sets our budget.', 'COMPLETE')
        ]:
            doc = dict(version=1, objective=dict(text='Repairs', quote=quote), items=[], checks=[check],
                       target='Plan', outcomes=[outcome])
            self.record.write_text(json.dumps(doc))
            for opts in ([], ['--review-roles']):
                reply = self.run_cli('handoff', '--record', str(self.record),
                                     '--root', str(self.record.parents[1]), *opts)
                self.assertEqual(reply.returncode, int(expected == 'CONTINUE'), reply.stdout + reply.stderr)
                self.assertEqual(json.loads(reply.stdout)['status'], expected)

    def test_packaged_validator_refuses_a_circular_replacement_without_hiding_decisions(self):
        self.record.parent.mkdir(parents=True)
        items = [dict(id=name, text=name, quote=name, status='commitment', replaces=[prior])
                 for name, prior in [('a', 'b'), ('b', 'a')]]
        record = dict(version=1, objective=dict(text='Ship', quote='Ship'), items=items, checks=[])
        self.record.write_text(json.dumps(record))
        before = self.record.read_bytes()
        result = self.run_cli('validate', '--record', str(self.record))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count('replaces must not form a cycle'), 2)
        self.assertEqual(self.record.read_bytes(), before)
        del items[0]['replaces']
        self.record.write_text(json.dumps(record))
        self.assertEqual(self.run_cli('validate', '--record', str(self.record)).returncode, 0)

    def test_pinned_handoff_uses_the_record_that_is_projected(self):
        import hashlib
        project = self.record.parent.parent
        self.record.parent.mkdir(parents=True)
        row = dict(id='guide', text='Draft available', owner='editor', acceptance='Read draft',
                   status='verified', evidence='Editor read the draft')
        record = dict(version=1, objective=dict(text='Ship the guide', quote='Ship the guide'),
                      target='approved guide', outcomes=[row], items=[], checks=[])
        self.record.write_text(json.dumps(record))
        pin = hashlib.sha256(self.record.read_bytes()).hexdigest()
        args = ('handoff', '--record', str(self.record), '--root', str(project))
        self.assertEqual(self.run_cli(*args, '--reviewed-record-sha256', pin).returncode, 0)
        row['owner'] = 'another editor'
        self.record.write_text(json.dumps(record))
        changed = self.run_cli(*args, '--reviewed-record-sha256', pin)
        self.assertEqual((changed.returncode, changed.stdout), (2, ''))
        self.assertIn('HANDOFF_RECORD_CHANGED', changed.stderr)
        self.assertEqual(json.loads(self.run_cli(*args).stdout)['outcomes'][0]['owner'], 'another editor')
        invalid = self.run_cli(*args, '--reviewed-record-sha256', 'bad')
        self.assertIn('INVALID_REVIEW_DIGEST', invalid.stderr)

    def test_packaged_stream_reports_each_request_and_recovers_from_bad_framing(self):
        import hashlib
        self.record.parent.mkdir(parents=True)
        self.record.write_text(json.dumps({'version': 1, 'objective': {'text': 'Plan', 'quote': 'Plan'}}))
        pin = hashlib.sha256(self.record.read_bytes()).hexdigest()
        args = ('handoff', '--record', str(self.record), '--root', str(self.record.parents[1]))
        original = self.run_cli(*args, '--reviewed-record-sha256', pin)
        result = self.run_cli(*args, '--stream', input='x' * 70000 + '\n\n' + pin + '\r\n' + pin)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual([r['sequence'] for r in rows], [1, 2, 3, 4])
        for row in rows[:2]:
            self.assertEqual(row['exit_code'], 2)
            self.assertIn('INVALID_REVIEW_DIGEST', row['errors'][0])
        for row in rows[2:]:
            self.assertEqual(row['exit_code'], original.returncode)
            self.assertEqual(row['report'], json.loads(original.stdout))
        self.assertEqual(self.run_cli(*args, '--stream', '--reviewed-record-sha256', pin, input='').returncode, 2)

    def test_runtime_exact_bytes_and_skill_boundaries(self):
        self.assertEqual((self.plugin/'scripts/_commitments_record.py').read_bytes(), (ROOT/'rumbo/scripts/record.py').read_bytes())
        skill = (self.plugin/'skills/commitments/SKILL.md').read_text()
        for phrase in ['explicit', 'not automatic', 'private session', 'transcript verification', 'CONTINUE', 'BOUNDED']:
            self.assertIn(phrase, skill)
        self.assertFalse((self.plugin/'hooks').exists())
    def test_init_validate_check_show_and_literal_quote(self):
        quote = 'Budget $450; keep `original` text.\n'
        result = self.run_cli('init', '--record', str(self.record), '--objective', 'Preserve decisions', '--quote', '-', input=quote)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('$450', self.record.read_text())
        self.assertIn('`original`', self.record.read_text())
        for command in ['validate', 'check', 'show']:
            result = self.run_cli(command, '--record', str(self.record))
            self.assertEqual(result.returncode, 0, result.stderr+result.stdout)

    def test_packaged_lookup_finds_then_opens_a_scoped_item(self):
        fixture = ROOT/'rumbo/tests/fixtures/workshop.json'
        self.record.parent.mkdir(parents=True)
        self.record.write_bytes(fixture.read_bytes())
        items = json.loads(self.record.read_bytes())['items']
        item = next(row for row in items if row['id'] == 'I2')
        for options in [('--question', 'maker-space team', '--max-chars', '750'),
                        ('--title', item['text'], '--max-chars', '750'),
                        ('--item', item['id'])]:
            with self.subTest(options=options):
                args = ('lookup', '--record', str(self.record), *options)
                result = self.run_cli(*args)
                canonical = subprocess.run(
                    [sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'), *args],
                    capture_output=True, text=True, cwd=self.base, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (canonical.returncode, canonical.stdout, canonical.stderr))
                self.assertIn(item['id'], result.stdout)
                if '--item' in options:
                    for field in ('quote', 'scope', 'status'):
                        self.assertIn(item[field], result.stdout)
        self.assertEqual(self.record.read_bytes(), fixture.read_bytes())

    def test_packaged_title_lookup_follows_only_recorded_replacements(self):
        self.record.parent.mkdir(parents=True)
        record = dict(version=1, objective=dict(text='Proofs', quote='Review proofs.'), items=[
            dict(id='prior', status='authorized', text='Café #1', quote='Send it.'),
            dict(id='latest', status='rejected', text='Proof', quote='Do not send.',
                 scope='external', replaces=['prior']),
            dict(id='other', status='authorized', text='Café #10', quote='Café #1')])
        raw = json.dumps(record).encode()
        self.record.write_bytes(raw)
        for title, code in [(' CAFE\u0301\t#1 ', 0), ('   ', 2), ('T' * 4097, 2)]:
            with self.subTest(length=len(title)):
                args = ('lookup', '--record', str(self.record), '--title', title)
                result = self.run_cli(*args)
                canonical = subprocess.run(
                    [sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'), *args],
                    capture_output=True, text=True, cwd=self.base, timeout=10)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (canonical.returncode, canonical.stdout, canonical.stderr))
                if code == 0:
                    self.assertEqual([json.loads(line) for line in result.stdout.splitlines()[1:-1]],
                                     [dict(id='latest', status='rejected', scope='external',
                                           recorded_quote='Do not send.', matched_history='prior')])
                else:
                    self.assertEqual(result.stdout, '')
        for flag in ('--question', '--item'):
            result = self.run_cli('lookup', '--record', str(self.record), '--title', 'Proof', flag, 'latest')
            self.assertEqual((result.returncode, result.stdout), (2, ''))
        self.assertEqual(self.record.read_bytes(), raw)

    def test_correction_trace_matches_canonical_and_points_to_matching_line(self):
        self.record.parent.mkdir(parents=True)
        chosen = 'Publish the Beacon guide.'
        doc = dict(version=1, objective=dict(text='Plan', quote='Plan the day.'),
                   items=[dict(id='guide', text=chosen, quote=chosen, status='authorized')], checks=[])
        self.record.write_text(json.dumps(doc))
        before = self.record.read_bytes()
        change = 'Publication of the Beacon guide is canceled.'
        turns = json.dumps([chosen, 'Other work.\n' * 20 + change, 'Previous wording:\n' + chosen])
        args = ['corrections', '--trace', '--record', str(self.record)]
        bundled = self.run_cli(*args, input=turns)
        canonical = subprocess.run([sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'), *args],
                                   input=turns, text=True, capture_output=True, timeout=10)
        self.assertEqual((bundled.returncode, canonical.returncode), (0, 0))
        self.assertEqual(bundled.stdout, canonical.stdout)
        data = json.loads(bundled.stdout)
        self.assertEqual(data['trace'], [dict(item_id='guide', source_turn=1, change_turn=2, status='review')])
        self.assertEqual(data['pending'][0]['later_named_correction'], change.rstrip('.'))
        self.assertEqual(self.record.read_bytes(), before)

    def test_review_links_match_the_source_and_keep_existing_fields(self):
        self.record.parent.mkdir(parents=True)
        quote = 'Publish the Lake bulletin.'
        doc = dict(version=1, objective=dict(text='Plan', quote='Plan.'),
                   items=[dict(id='lake', text=quote, quote=quote, status='authorized')], checks=[])
        raw = json.dumps(doc).encode()
        self.record.write_bytes(raw)
        turns = json.dumps([quote, 'New plan. Hold the Lake bulletin until we hear back.'])
        args = ['corrections', '--record', str(self.record)]
        for opts in ([], ['--trace']):
            before = self.run_cli(*args, *opts, input=turns)
            linked = self.run_cli(*args, *opts, '--review-links', input=turns)
            source = subprocess.run([sys.executable, '-I', '-S', str(ROOT/'rumbo/scripts/record.py'),
                                     *args, *opts, '--review-links'], input=turns, text=True,
                                    capture_output=True, timeout=10, cwd=self.base)
            self.assertEqual((before.returncode, linked.returncode, source.returncode), (0, 0, 0))
            self.assertEqual(linked.stdout, source.stdout)
            report = json.loads(linked.stdout)
            self.assertEqual(report.pop('omitted_review_links'), 0)
            self.assertEqual(report.pop('review_links'), [dict(item_id='lake', source_turn=1, turn=2,
                                                             cue='Hold', start=10, terms=['bulletin', 'lake'])])
            self.assertEqual(report, json.loads(before.stdout))
        self.assertEqual(raw, self.record.read_bytes())

    def test_packaged_corrections_uses_only_regular_stdin_and_does_not_write(self):
        self.record.parent.mkdir(parents=True)
        chosen = "Approve the blue cover"
        record = dict(version=1, objective=dict(text="Draft a report", quote="Draft a report"),
                     items=[dict(id="cover", text="Blue cover", quote=chosen,
                                 status="commitment")], checks=[])
        self.record.write_text(json.dumps(record))
        before = self.record.read_bytes()
        args = ("corrections", "--record", str(self.record))
        for turns, expected in (
                ([chosen, "Cancel the blue cover."], ["cover"]),
                (["Cancel the blue cover.", "I " + chosen.lower() + "."], []),
                ([chosen, "Cancel the blue cover?", "Example: Cancel the blue cover."], []),
                ([chosen, "Cancel the blue cover, if approved."], []),
                ([chosen, "Cancel the blue cover...?"], []),
                ([chosen, "Cancel the blue cover... unless the designer objects."], []),
                ([chosen, "Cancel the blue cover", "I " + chosen.lower() + "."], []),
                ([chosen, "Cancel the blue cover", "Restore the blue cover"], []),
                ([chosen, "Cancel the blue cover", chosen + "."], [])):
            with self.subTest(turns=turns):
                result = self.run_cli(*args, input=json.dumps(turns))
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual([match["item_id"] for match in report["pending"]], expected)
                self.assertFalse(report["verified_provenance"])
                self.assertFalse(report["record_changed"])
        for value in ("{}", "[]", "[1]", json.dumps(["x"*20001]), "[" + " " * 66000 + "]"):
            self.assertEqual(self.run_cli(*args, input=value).returncode, 2)
        self.assertEqual(self.run_cli(*args, "--transcript", "private.jsonl", input="[]").returncode, 2)
        self.assertEqual(self.record.read_bytes(), before)
        self.assertEqual(list(self.record.parent.iterdir()), [self.record])

    def test_denied_hook_and_transcript_surface_no_writes(self):
        for args in [('stop-gate',), ('pre-write',),
                     ('check','--record',str(self.record),'--transcript','private.jsonl'),
                     ('check','--record',str(self.record),'--trans','private.jsonl'),
                     ('lookup','--record',str(self.record),'--item','I2','--transcript','private.jsonl')]:
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2, result.stdout+result.stderr)
        self.assertFalse(self.record.exists())
    def test_help_and_missing_record_have_no_initialization(self):
        self.assertEqual(self.run_cli('--help').returncode, 0)
        self.assertEqual(self.run_cli('check').returncode, 2)
        self.run_cli('show', '--record', str(self.record))
        self.assertFalse(self.record.parent.exists())
    def test_check_propagates_results_and_preserves_bytes(self):
        cases = [('Cost $100; budget $500.', 100, 0, 'PASS'),
                 ('Cost $600; budget $500.', 600, 1, 'FAIL'),
                 ('Budget $500.', 100, 1, 'UNSOURCED')]
        self.record.parent.mkdir(parents=True)
        for quote, amount, code, marker in cases:
            record = {'version':1, 'objective':{'text':'Check budget', 'quote':quote},
                      'items':[], 'checks':[{'id':'C1', 'kind':'within_budget',
                          'amounts':[amount], 'total_cap':500, 'refs':[]}]}
            self.record.write_text(json.dumps(record))
            before=self.record.read_bytes()
            result=self.run_cli('check','--record',str(self.record))
            canonical=subprocess.run([sys.executable,'-I','-S',str(ROOT/'rumbo/scripts/record.py'),
                'check','--record',str(self.record)],capture_output=True,text=True,timeout=10)
            self.assertEqual((result.returncode,result.stdout,result.stderr),
                             (canonical.returncode,canonical.stdout,canonical.stderr))
            self.assertEqual(result.returncode,code,result.stdout+result.stderr)
            self.assertIn(marker,result.stdout)
            self.assertEqual(before,self.record.read_bytes())

    def test_packaged_handoff_keeps_runnable_and_blocked_rows_distinct(self):
        target=self.record.parents[1]
        target.mkdir(parents=True)
        artifact=target/'report.txt';artifact.write_text('reviewed report\n')
        import hashlib
        digest=hashlib.sha256(artifact.read_bytes()).hexdigest()
        record={'version':1,'objective':{'text':'Build report and index','quote':'Build report and index.'},
                'target':'the report packet in this project','items':[],'checks':[],
                'outcomes':[
                    {'id':'O1','text':'Report saved','owner':'worker','acceptance':'report.txt has reviewed bytes',
                     'status':'verified','evidence':'read back report.txt',
                     'artifacts':[{'path':'report.txt','sha256':digest}]},
                    {'id':'O2','text':'Index saved','owner':'worker','acceptance':'index.txt names report.txt',
                     'status':'runnable','next_action':'write and read back index.txt'},
                    {'id':'O3','text':'Owner accepts packet','owner':'project owner','acceptance':'owner decision recorded',
                     'status':'blocked','blocker':'owner decision unavailable','restart_trigger':'owner records decision'}]}
        self.record.parent.mkdir(parents=True);self.record.write_text(json.dumps(record))
        result=self.run_cli('handoff','--record',str(self.record),'--root',str(target))
        self.assertEqual(result.returncode,1,result.stdout+result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['status'],'CONTINUE')
        self.assertEqual(report['outcomes'][0]['artifacts'][0]['state'],'current')
        self.assertEqual(report['outcomes'][1]['next_action'],'write and read back index.txt')
        self.assertEqual(report['outcomes'][2]['restart_trigger'],'owner records decision')
    def test_init_refuses_existing_record_without_overwriting(self):
        self.record.parent.mkdir(parents=True)
        self.record.write_text('user edits must survive')
        result=self.run_cli('init','--record',str(self.record),'--objective','new','--quote','new')
        self.assertEqual(result.returncode,1)
        self.assertIn('RECORD_EXISTS',result.stderr)
        self.assertEqual(self.record.read_text(),'user edits must survive')
    def test_missing_or_symlink_runtime_fails_closed(self):
        runtime=self.plugin/'scripts/_commitments_record.py'
        runtime.unlink()
        decoy=self.base/'rumbo/scripts/record.py'
        decoy.parent.mkdir(parents=True)
        marker=self.base/'decoy-executed'
        decoy.write_text('from pathlib import Path\nPath('+repr(str(marker))+').write_text("executed")\n')
        for symlink in (False, True):
            if symlink:
                runtime.symlink_to(decoy)
            result=self.run_cli('show','--record',str(self.record))
            self.assertEqual(result.returncode,2,result.stdout+result.stderr)
            self.assertIn('Bundled commitments runtime is missing',result.stderr)
            self.assertFalse(marker.exists())
    def test_show_ignores_hook_stdin_and_never_creates_markers(self):
        state=self.base/'hook state'
        command=[sys.executable,'-I','-S',str(self.plugin/'scripts/commitments.py'),
                 'show','--record',str(self.record)]
        result=subprocess.run(command,input=json.dumps({'session_id':'synthetic-session',
            'prompt':'Plan a workshop schedule and budget'}),text=True,capture_output=True,
            env=dict(os.environ,RUMBO_STATE_DIR=str(state)),timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout,'')
        self.assertFalse(state.exists())
        self.assertFalse(self.record.exists())
        process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            env=dict(os.environ,RUMBO_STATE_DIR=str(state)))
        try:
            self.assertEqual(process.wait(timeout=3),0)
        finally:
            if process.poll() is None: process.kill();process.wait()
            for stream in (process.stdin,process.stdout,process.stderr):stream.close()
    def test_hosted_packages_exclude_local_commitments(self):
        config = {key:'https://rumbo.company.dev/'+key for key in ['website_url','support_url','privacy_url','terms_url','video_url']}
        config.update(mcp_url='https://rumbo.company.dev/mcp',attestations={g:True for g in GATES})
        for name,builder,args in [('public',build_submission,[config]),('sites',build_review_draft,[{'mcp_url':config['mcp_url']}])]:
            target=self.base/(name+'.zip');builder(ROOT,target,*args)
            with zipfile.ZipFile(target) as z:
                self.assertFalse(any('/skills/commitments/' in n or '/scripts/commitments' in n or '_commitments_record' in n for n in z.namelist()))
