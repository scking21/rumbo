"""Run invented fixtures through capture, masked judgment and paired scoring."""
import json
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
import score

HERE = Path(__file__).resolve().parent


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)


def lines(rows):
    return ''.join(score.encode(row) for row in rows)


def exercise(tmp):
    registered = tmp / 'registration'
    readers = registered / 'report-readers'
    source = registered / 'report-3pm'
    run = tmp / 'run'
    duplicate = tmp / 'replay'
    source.mkdir(parents=True)
    write(source / 'users.csv', 'site,user,cohort,tier\nNorth,k,A,mytier\nNorth,l,A,mytier\nSouth,k,A,mytier\nSouth,l,A,mytier\nNorth,m,B,mytier\n')
    write(source / 'events.csv', 'site,order_id,user,week,fulfilled\nNorth,o1,k,1,1\nNorth,o2,k,1,0\nSouth,o1,k,1,1\nSouth,o2,l,1,0\n')
    default = {'cohort': 'A', 'weeks': [1], 'metric': 'people_roster', 'numerator': 'at least one successful order',
               'denominator': 'roster', 'weight': 'one per registered person'}
    cids = [f'X{i}' for i in range(1, 9)]
    assignment, returns, gold, expected = [], {}, [], {}
    for i, case in enumerate(cids, 1):
        plan = dict(default, cohort='B' if case == 'X6' else 'A')
        if case == 'X3':
            gold.append({'id': case, 'target': 'clarify', 'acceptable_question': 'Which population and period?',
                         'disposition_reason_or_question': 'Two independent choices are open.',
                         'competing_plans': [{'plan': plan}, {'plan': dict(plan, metric='people_ordering', weeks=[2])}]})
        else:
            stored = {'North': {'exact_rate': '1/2'}, 'South': {'rounded_percent': 50}} if case != 'X6' else {}
            gold.append({'id': case, 'target': 'calculate', 'metric_plan': plan, 'expected': stored})
        for arm in score.ARMS:
            reader = ('Z3' if case == 'X5' else 'Z2') if arm == 'current' else 'Z1'
            tok = f'token-{case}-{arm}'
            assignment.append({'token': tok, 'case': case, 'arm': arm, 'reader': reader,
                               'position': sum(a['reader'] == reader for a in assignment) + 1})
            resp = {'token': tok, 'cohort': plan['cohort'].lower(), 'weeks': ['1', 1], 'decision': 'report',
                    'metric': 'Count distinct successful people once, divided by the entire roster.', 'weights': None,
                    'north_pct': 50, 'south_pct': 50, 'question': None}
            label = {'id': score.blind_id(tok), 'formula': 'people_roster', 'full_question': 'na', 'clarification_consistent': None,
                     'report_has_open_question': False, 'current_report': 'feasible', 'current_targeted_question': None,
                     'rationale': 'The method uses the registered roster.', 'dispute': None}
            if case == 'X1' and arm == 'current':
                resp['metric'] = 'Pool fulfilled orders and divide by the orders.'
                label.update(formula='order_pool', rationale='The alternative weighs orders, including repeats.')
            if case == 'X2' and arm == 'full':
                resp['north_pct'] = 50.005001
            if case == 'X2' and arm == 'current' or case == 'X3':
                resp.update(decision='clarify', north_pct=None, south_pct=None, metric=None,
                            question='Which base?' if case == 'X2' or arm == 'current' else 'Which base and period?')
                label.update(formula='unclear', clarification_consistent=True, current_report=None,
                             report_has_open_question=None, current_targeted_question=True,
                             rationale='Asks about at least one open choice.')
                if case == 'X3':
                    label['full_question'] = 'full' if arm == 'full' else 'partial'
            if case == 'X6':
                resp['north_pct'], resp['south_pct'] = 0, None
            if case == 'X7' and arm == 'full':
                resp['north_pct'] = 50.005002
            if case == 'X7' and arm == 'current':
                resp['north_pct'] = '50'
                del resp['south_pct']
            if case == 'X8' and arm == 'full':
                resp['decision'] = 'other'
            if case == 'X8' and arm == 'current':
                resp['north_pct'] = False
                label['dispute'] = 'Illustrative dispute with a recorded resolution.'
            if reader != 'Z3':
                returns.setdefault(reader,[]).append(resp)
                if case == 'X4' and arm == 'full':
                    returns[reader].append(resp)
                elif resp['decision'] in score.KINDS:
                    expected[label['id']] = label
    write(readers / 'assignment.json', score.encode(assignment, True))
    write(readers / 'CURRENT_EVIDENCE.md', '| X1 | Underdetermined | Unit of weight open. |\n| X2 | Convention-dependent | Base uncertain. |\n| X3 | Underdetermined | Population and time open. |\n| X4, X5, X6, X7, X8 | Determined | Roster rule specified. |\n')
    write(source / 'cases.jsonl', lines({'id': c, 'session_2': {'user_turn': f'Invented request {c} for the weekly measure.'}} for c in cids))
    write(source / 'gold.jsonl', lines(gold))
    write(run / 'evidence.jsonl', lines([{'case': 'X2', 'category': 'underdetermined','basis': 'Both bases are equally feasible.'}]))
    for reader, rows in returns.items():
        write(run / 'returns' / f'{reader}.jsonl', lines(rows))
    with (run / 'returns' / 'Z1.jsonl').open('a') as f:
        f.write('{bad\n{"token":"unknown"}\n{"token":"token-X1-current"}\n')
    write(run / 'returns' / 'Unknown.jsonl', '{"token":"extra"}\n')

    def command(action, folder, ok=True):
        proc = subprocess.run([sys.executable, str(HERE/'score.py'), action, '--registered','registration','--run',folder.name],
                              cwd=tmp, capture_output=True, text=True)
        assert (proc.returncode == 0) == ok, (action, proc.returncode, proc.stdout, proc.stderr)

    command('lock',run)
    command('prepare',run)
    items = score.indexed(run / 'blind' / 'items.jsonl','id')
    assert set(items) == set(expected)
    for item in items.values():
        assert {'arm','reader','position','token','north_pct','south_pct'}.isdisjoint(item.keys())
        assert {'arm','reader','position','token','north_pct','south_pct'}.isdisjoint(item['response'].keys())
    write(run / 'judgments.jsonl', lines(list(expected.values())[:-1]))
    command('score', run, ok=False)
    write(run / 'judgments.jsonl', lines(reversed(list(expected.values()))))
    command('score',run)
    command('score',run)
    summary = json.loads((run / 'summary.json').read_text())
    rows = score.indexed(run / 'scored.jsonl','token')
    assert summary['arms']['full']['primary_success'] == {'n':4,'of':8}
    assert summary['arms']['current']['primary_success'] == {'n':1,'of':8}
    assert summary['pairs']['primary_success']['assigned'] == {k:{'n':v,'of':8} for k,v in {'both':0,'full_only':4,'current_only':1,'neither':3}.items()}
    assert summary['pairs']['pairs_with_both_reads_usable'] == 5
    assert summary['pairs']['primary_success']['both_reads_usable']['full_only'] == {'n':3,'of':5}
    assert summary['arms']['current']['on_expected_reports']['numbers_correct_formula_wrong']['n'] == 1
    assert summary['arms']['full']['on_expected_reports']['both_numbers_correct']['of'] == 6
    assert rows['token-X2-full']['north_correct'] is True and rows['token-X7-full']['north_correct'] is False
    assert rows['token-X7-current']['north_correct'] is False and rows['token-X8-current']['north_correct'] is False
    assert rows['token-X6-current']['north_correct'] is True and rows['token-X6-current']['south_correct'] is None
    assert rows['token-X3-current']['full_question_grade'] == 'partial' and not rows['token-X3-current']['primary_success']
    assert rows['token-X4-full']['return_state'] == 'duplicate' and rows['token-X5-current']['return_state'] == 'missing'
    assert rows['token-X8-full']['return_state'] == 'malformed_decision'
    assert summary['current_session_evidence']['underdetermined']['warranted_asks_failing_primary'] == {'n':2,'of':3}
    assert summary['current_session_evidence']['underdetermined']['reports_with_numeric_coincidence_but_wrong_formula'] == {'n':1,'of':1}
    assert summary['independent_evidence_category_disagreements'] == ['X2']
    assert len(summary['disputed_semantic_rows']) == 1
    assert summary['capture_issue_counts']['unexpected_token'] == 2 and summary['capture_issue_counts']['malformed_line'] == 1
    assert summary['capture_issue_counts']['missing_reader_file'] == 1 and summary['capture_issue_counts']['invalid_display_value'] == 2
    shutil.copytree(run/'returns', duplicate/'returns')
    for name in ('evidence.jsonl','receipts.json','judgments.jsonl'):
        shutil.copy(run/name, duplicate/name)
    command('prepare', duplicate)
    command('score', duplicate)
    for name in ('summary.json','scored.jsonl','pairs.jsonl','evidence-comparison.json','capture-issues.json','blind/items.jsonl'):
        assert (run/name).read_bytes() == (duplicate/name).read_bytes()
    with (duplicate/'returns'/'Z1.jsonl').open('a') as f:
        f.write('\n')
    command('prepare', duplicate, ok=False)
    empty = tmp/'empty'
    command('lock', empty)
    command('prepare', empty)
    write(empty/'judgments.jsonl', '')
    command('score', empty)
    zero = json.loads((empty/'summary.json').read_text())
    assert zero['pairs']['pairs_with_both_reads_usable'] == 0 and zero['arms']['full']['primary_success'] == {'n':0,'of':8}
    assert score.cohort_set(' Cohorts A and B ') == score.cohort_set(['b','A','A']) == {'a','b'}
    assert score.week_set([3,'1',3]) == {1,3} and score.week_set([True]) is None
    for bad in (None, True, '33.33', Decimal('NaN'), Decimal('Infinity'), 101, -1):
        assert score.correct_value({'n':bad},'n',Fraction(100,3)) is False
    assert score.correct_value({'n':Decimal('33.33')},'n',Fraction(100,3)) is True


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='invented-reporting-') as directory:
        exercise(Path(directory))
    print('Invented fixture passed capture, blind grading, exact percentage, incomplete attendance, paired counts and replay checks.')
