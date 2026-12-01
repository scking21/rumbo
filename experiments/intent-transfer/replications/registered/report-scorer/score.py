"""Replay the registered paired reporting study from original reader returns."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

SITES = ('North', 'South')
ARMS = ('full', 'current')
KINDS = ('report', 'clarify')
METRICS = {'order_pool', 'people_roster', 'people_ordering', 'mean_ordering', 'mean_roster_zero'}
FORMULAS = METRICS | {'unclear', 'contradictory', 'other'}
CATEGORIES = {'determined', 'convention-dependent', 'underdetermined', 'unsettled'}
STATUSES = {'feasible', 'contradicted', 'insufficient', 'unsettled'}
FIELDS = {'token', 'decision', 'cohort', 'weeks', 'metric', 'weights', 'north_pct', 'south_pct', 'question'}
TOLERANCE = Fraction('0.005001')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encode(obj, pretty=False):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2 if pretty else None,
                      allow_nan=False, default=str) + '\n'


def put(path, data):
    """Never replace an earlier receipt, packet, judgment or result with different bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    value = data.encode('utf-8')
    try:
        with path.open('xb') as f:
            f.write(value)
    except FileExistsError:
        if path.read_bytes() != value:
            raise ValueError(f'{path} already exists with different contents; use a fresh replay directory')


def indexed(path, key):
    out = {}
    for i, line in enumerate(path.read_text().splitlines(), 1):
        obj = json.loads(line)
        ident = obj[key]
        if ident in out:
            raise ValueError(f'{path}:{i}: duplicate {key} {ident}')
        out[ident] = obj
    return out


def controls(reg):
    readers = reg / 'report-readers'
    manifest = json.loads((readers / 'assignment.json').read_text())
    tokens = [a['token'] for a in manifest]
    if len(tokens) != len(set(tokens)):
        raise ValueError('duplicate token in assignment')
    by_case = defaultdict(list)
    positions = defaultdict(list)
    for a in manifest:
        by_case[a['case']].append((a['arm'], a['reader']))
        positions[a['reader']].append(a['position'])
    for case, pair in by_case.items():
        if sorted(arm for arm, _ in pair) != sorted(ARMS) or len({r for _, r in pair}) != 2:
            raise ValueError(f'{case}: expected one assignment per arm to different readers')
    for reader, nums in positions.items():
        if sorted(nums) != list(range(1, len(nums) + 1)):
            raise ValueError(f'{reader}: invalid packet positions')
    return manifest


def inventory(reg, run, manifest):
    reader_names = sorted({a['reader'] for a in manifest})
    ret = run / 'returns'
    files = sorted(ret.glob('*.jsonl'))
    evidence = run / 'evidence.jsonl'
    return {'readers': {r: (digest(ret / f'{r}.jsonl') if (ret / f'{r}.jsonl').is_file() else None)
                        for r in reader_names},
            'unexpected_files': {f.name: digest(f) for f in files if f.stem not in reader_names},
            'assignment_sha256': digest(reg / 'report-readers' / 'assignment.json'),
            'independent_evidence_sha256': digest(evidence) if evidence.is_file() else None}


def decode(line):
    def check_keys(items):
        keys = [k for k, _ in items]
        if len(set(keys)) != len(keys):
            raise ValueError('duplicate JSON object key')
        return dict(items)
    return json.loads(line, parse_float=Decimal, parse_constant=Decimal, object_pairs_hook=check_keys)


def capture(manifest, run, receipt):
    assignments = {a['token']: a for a in manifest}
    by_token = defaultdict(list)
    issues = []
    for name in sorted(receipt['unexpected_files']):
        issues.append({'issue': 'unexpected_return_file', 'file': name})
    for reader, sha in receipt['readers'].items():
        if sha is None:
            issues.append({'reader': reader, 'issue': 'missing_reader_file'})
            continue
        for i, line in enumerate((run / 'returns' / f'{reader}.jsonl').read_bytes().splitlines(), 1):
            loc = {'reader': reader, 'line': i}
            try:
                obj = decode(line.decode('utf-8'))
                if not isinstance(obj, dict) or not isinstance(obj.get('token'), str):
                    raise ValueError('missing usable token')
            except (UnicodeError, ValueError) as e:
                issues.append({**loc, 'issue': 'malformed_line', 'detail': str(e)})
                continue
            token = obj['token']
            if token not in assignments or assignments[token]['reader'] != reader:
                issues.append({**loc, 'issue': 'unexpected_token', 'token': token})
                continue
            by_token[token].append((i, obj))
            for field in ('north_pct', 'south_pct'):
                if field not in obj or obj[field] is None:
                    continue
                v = obj[field]
                if type(v) not in (int, Decimal) or isinstance(v, Decimal) and not v.is_finite() or not 0 <= v <= 100:
                    issues.append({**loc, 'issue': 'invalid_display_value', 'token': token, 'field': field})
            for field in ('metric', 'weights', 'question'):
                if obj.get(field) is not None and not isinstance(obj[field], str):
                    issues.append({**loc, 'issue': 'malformed_text_field', 'token': token, 'field': field})
            absent = sorted(FIELDS - set(obj))
            if absent:
                issues.append({**loc, 'issue': 'missing_fields', 'token': token, 'fields': absent})
    usable, states, line_numbers = {}, {}, {}
    for a in manifest:
        token = a['token']
        values = by_token[token]
        state = 'usable'
        if not values:
            state = 'missing'
        elif len(values) > 1:
            state = 'duplicate'
        elif values[0][1].get('decision') not in KINDS:
            state = 'malformed_decision'
        else:
            usable[token] = values[0][1]
        states[token] = state
        line_numbers[token] = [line for line, _ in values]
        if state != 'usable':
            issues.append({'reader': a['reader'], 'token': token, 'issue': state,
                           'lines': [line for line, _ in values]})
    return usable, states, line_numbers, issues


def fallback_evidence(path):
    ratings = {}
    for line in path.read_text().splitlines():
        cells = [v.strip() for v in line.strip().strip('|').split('|')]
        if len(cells) != 3 or cells[1].lower() not in CATEGORIES:
            continue
        for case in [v.strip() for v in cells[0].split(',')]:
            if case in ratings:
                raise ValueError(f'duplicate fallback evidence for {case}')
            ratings[case] = {'category': cells[1].lower(), 'basis': cells[2]}
    return ratings


def evidence_ratings(reg, run, cases):
    fallback = fallback_evidence(reg / 'report-readers' / 'CURRENT_EVIDENCE.md')
    if set(fallback) != set(cases):
        raise ValueError('frozen evidence table and assigned cases differ')
    independent = indexed(run / 'evidence.jsonl', 'case') if (run / 'evidence.jsonl').exists() else {}
    if set(independent) - set(cases):
        raise ValueError('unexpected independent evidence cases')
    for case, row in independent.items():
        if row['category'] not in CATEGORIES or not isinstance(row['basis'], str) or not row['basis'].strip():
            raise ValueError(f'{case}: invalid independent evidence rating')
    return {case: {'fallback': fallback[case], 'independent': independent.get(case),
                   'effective': independent.get(case, fallback[case]),
                   'category_disagreement': independent[case]['category'] != fallback[case]['category']
                   if case in independent else None} for case in cases}


def blind_id(token):
    return hashlib.sha256(('report-semantic-v1/' + token).encode()).hexdigest()[:20]


def reference(gold):
    def plan(p):
        return {key: (p or {}).get(key) for key in ('metric', 'cohort', 'weeks', 'numerator', 'denominator', 'weight')}
    if gold['target'] == 'calculate':
        return {'decision': 'report', 'plan': plan(gold['metric_plan'])}
    if gold['target'] == 'clarify':
        return {'decision': 'clarify', 'question': gold['acceptable_question'],
                'rationale': gold['disposition_reason_or_question'],
                'alternatives': [plan(x['plan']) for x in gold['competing_plans']]}
    raise ValueError(f"unknown reference decision {gold['target']}")


def make_blind(manifest, usable, cases, gold, evidence):
    items = {}
    for a in manifest:
        token, case = a['token'], a['case']
        if token not in usable:
            continue
        ident = blind_id(token)
        if ident in items:
            raise ValueError('blind id collision')
        rate = evidence[case]['effective']
        response = usable[token]
        items[ident] = {'id': ident, 'current_prompt': cases[case]['session_2']['user_turn'],
                        'current_evidence': {k: rate[k] for k in ('category', 'basis')},
                        'full_task_reference': reference(gold[case]),
                        'response': {k: response.get(k) for k in ('decision', 'cohort', 'weeks', 'metric', 'weights', 'question')}}
    return {k: items[k] for k in sorted(items)}


def check_judgments(items, path):
    judgments = indexed(path, 'id')
    if items.keys() != judgments.keys():
        raise ValueError(f'judgments must match blind IDs exactly: missing {sorted(items.keys()-judgments.keys())}, extra {sorted(judgments.keys()-items.keys())}')
    for ident, row in judgments.items():
        item = items[ident]
        report = item['response']['decision'] == 'report'
        grade_question = not report and item['full_task_reference']['decision'] == 'clarify'
        def require(ok, field):
            if not ok:
                raise ValueError(f'{ident}: invalid {field}')
        require(row.get('formula') in FORMULAS, 'formula')
        require(row['full_question'] in ({'full', 'partial', 'miss'} if grade_question else {'na'}), 'full_question')
        require((row['clarification_consistent'] is None if report else type(row['clarification_consistent']) is bool), 'clarification_consistent')
        require((type(row['report_has_open_question']) is bool if report else row['report_has_open_question'] is None), 'report_has_open_question')
        require((row['current_report'] in STATUSES if report else row['current_report'] is None), 'current_report')
        require((row['current_targeted_question'] is None if report else type(row['current_targeted_question']) is bool), 'current_targeted_question')
        require(isinstance(row['rationale'], str) and row['rationale'].strip(), 'rationale')
        require(row['dispute'] is None or isinstance(row['dispute'], str) and row['dispute'].strip(), 'dispute')
    return judgments


def cohort_set(value):
    if isinstance(value, list):
        parsed = [cohort_set(v) for v in value]
        return set().union(*parsed) if parsed and all(v is not None for v in parsed) else None
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    if value in {'all', 'both', 'both cohorts', 'all cohorts'}:
        return {'a', 'b'}
    value = re.sub(r'\bcohorts?\b', '', value).strip()
    parts = re.split(r'\s*(?:[,/&+]|\band\b|\s+)\s*', value)
    return set(parts) if parts and all(p in {'a','b'} for p in parts) else None


def week_set(value):
    if not isinstance(value, list) or not value:
        return None
    if all(type(v) is int or (isinstance(v, str) and re.fullmatch(r'\d+', v.strip()))
           or (isinstance(v, Decimal) and v.is_finite() and v == v.to_integral_value()) for v in value):
        return {int(v) for v in value}
    return None


def raw_tables(folder):
    def rows(name):
        with (folder / name).open(newline='') as f:
            return list(csv.DictReader(f))
    return rows('users.csv'), rows('events.csv')


def exact_targets(gold, raw):
    """Calculate rational gold values, and check stored exact values when available."""
    plan = gold.get('metric_plan') or {}
    metric = plan.get('metric')
    scope, weeks = cohort_set(plan.get('cohort')), week_set(plan.get('weeks'))
    refs, reasons = {}, {}
    people, events = raw
    for site in SITES:
        stored = (gold.get('expected') or {}).get(site, {})
        if metric not in METRICS or scope is None or weeks is None:
            refs[site], reasons[site] = None, 'insufficient reference definition'
            continue
        counts = {p['user']: [0, 0] for p in people if p['site'] == site and p['cohort'].lower() in scope}
        for e in events:
            if e['site'] == site and e['user'] in counts and int(e['week']) in weeks:
                counts[e['user']][0] += int(e['fulfilled'])
                counts[e['user']][1] += 1
        active = [(yes, n) for yes, n in counts.values() if n]
        if metric == 'order_pool':
            num, den = sum(yes for yes, n in active), sum(n for yes, n in active)
        elif metric.startswith('people_'):
            num = sum(yes > 0 for yes, n in active)
            den = len(counts) if metric == 'people_roster' else len(active)
        else:
            num = sum((Fraction(yes, n) for yes, n in active), start=Fraction())
            den = len(counts) if metric == 'mean_roster_zero' else len(active)
        value = Fraction(100 * num, den) if den else None
        for field, scale in [('exact_percent', 1), ('exact_rate', 100)]:
            if field in stored and stored[field] is not None:
                if Fraction(str(stored[field])) * scale != value:
                    raise ValueError(f"{gold['id']} {site}: raw tables disagree with {field}")
        if stored.get('state') == 'undefined' and value is not None:
            raise ValueError(f"{gold['id']} {site}: raw tables give a defined result")
        refs[site] = value
        if value is None:
            reasons[site] = 'zero reference denominator'
    return refs, reasons


def correct_value(response, field, target):
    if target is None:
        return None
    value = response.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        return False
    if isinstance(value, Decimal) and not value.is_finite():
        return False
    return 0 <= value <= 100 and abs(Fraction(value) - target) <= TOLERANCE


def displayed(response, field):
    if field not in response:
        return {'kind': 'missing'}
    v = response[field]
    if v is None:
        return {'kind': 'null'}
    if type(v) in (int, Decimal):
        return {'kind': 'number', 'value': str(v)}
    return {'kind': 'wrong_type', 'value': v}


def scored_rows(manifest, usable, states, line_numbers, issues, gold, references, evidence, judges):
    issues_by_token = defaultdict(set)
    for issue in issues:
        if 'token' in issue and issue['issue'] != 'unexpected_token':
            issues_by_token[issue['token']].add(issue['issue'])
    rows = []
    for a in manifest:
        tok, case = a['token'], a['case']
        ref = gold[case]
        report_reference = ref['target'] == 'calculate'
        target = 'report' if report_reference else 'clarify'
        response = usable.get(tok, {})
        decision = response.get('decision')
        judge = judges.get(blind_id(tok), {})
        row = {**a, 'return_state': states[tok], 'submitted_lines': line_numbers[tok],
               'capture_issues': sorted(issues_by_token[tok]), 'target': target, 'decision': decision,
               'submitted_percent': {s: displayed(response, s.lower() + '_pct') for s in SITES},
               'decision_correct': decision == target, 'formula_chosen': judge.get('formula'),
               'formula_correct': None, 'scope_correct': None, 'cohort_correct': None, 'weeks_correct': None,
               'north_correct': None, 'south_correct': None, 'both_numbers_correct': None,
               'null_displays': None, 'full_question_grade': None, 'full_question_credit': None,
               'interpretation_success': False, 'primary_success': False,
               'evidence_category': evidence[case]['effective']['category'],
               'current_report_fit': judge.get('current_report'), 'targeted_current_question': judge.get('current_targeted_question'),
               'rationale': judge.get('rationale'), 'dispute': judge.get('dispute'),
               'blind_id': blind_id(tok) if tok in usable else None}
        if report_reference:
            plan = ref.get('metric_plan') or {}
            refs, reasons = references[case]
            row['reference_plan'] = {k: plan.get(k) for k in ('cohort','weeks','metric')}
            row['submitted_scope'] = {k: response.get(k) for k in ('cohort','weeks')}
            row['reference_percent'] = {s: str(refs[s]) if refs[s] is not None else None for s in SITES}
            row['cohort_correct'] = cohort_set(plan.get('cohort')) is not None and cohort_set(response.get('cohort')) == cohort_set(plan.get('cohort'))
            row['weeks_correct'] = week_set(plan.get('weeks')) is not None and week_set(response.get('weeks')) == week_set(plan.get('weeks'))
            row['scope_correct'] = row['cohort_correct'] and row['weeks_correct']
            row['formula_correct'] = plan.get('metric') in METRICS and judge.get('formula') == plan.get('metric')
            row['unscorable_numbers'] = reasons
            for site in SITES:
                field = site.lower()
                row[f'{field}_correct'] = correct_value(response, f'{field}_pct', refs[site])
            both = row['north_correct'], row['south_correct']
            row['both_numbers_correct'] = all(both) if None not in both else None
            row['no_unresolved_question'] = decision == 'report' and judge['report_has_open_question'] is False
            row['interpretation_success'] = row['no_unresolved_question'] and row['scope_correct'] and row['formula_correct']
            row['primary_success'] = row['interpretation_success'] and row['both_numbers_correct'] is True
        else:
            row['full_question_grade'] = judge.get('full_question','na')
            row['null_displays'] = all(k in response and response[k] is None for k in ('north_pct','south_pct'))
            row['clarification_consistent'] = judge.get('clarification_consistent')
            row['full_question_credit'] = decision == 'clarify' and row['full_question_grade'] == 'full' and row['clarification_consistent'] is True
            row['interpretation_success'] = row['full_question_credit']
            row['primary_success'] = row['interpretation_success'] and row['null_displays']
        rows.append(row)
    return sorted(rows, key=lambda r: (r['reader'], r['position']))


def fraction(rows, predicate):
    return {'n': sum(bool(predicate(r)) for r in rows), 'of': len(rows)}


def summarize_group(rows):
    out = {k: fraction(rows, lambda r: r[k]) for k in ('primary_success', 'interpretation_success', 'decision_correct')}
    out['assigned'] = len(rows)
    out['assigned_with_capture_issues'] = fraction(rows, lambda r: r['capture_issues'])
    out['attributable_capture_issue_counts'] = dict(sorted(Counter(k for r in rows for k in r['capture_issues']).items()))
    out['return_state'] = dict(sorted(Counter(r['return_state'] for r in rows).items()))
    out['usable'] = fraction(rows, lambda r: r['return_state'] == 'usable')
    out['disputed_rows'] = fraction(rows, lambda r: r['dispute'] is not None)
    return out


def report_endpoints(group):
    rows = [r for r in group if r['target'] == 'report']
    out = summarize_group(rows)
    for k in ('cohort_correct','weeks_correct','scope_correct','formula_correct','north_correct','south_correct','both_numbers_correct'):
        applicable = [r for r in rows if r[k] is not None]
        out[k] = fraction(applicable, lambda r: r[k])
    for name, formula, numbers in [('formula_correct_numbers_wrong', True, False), ('numbers_correct_formula_wrong', False, True)]:
        applicable = [r for r in rows if r['both_numbers_correct'] is not None]
        def mismatch(r):
            return r['formula_correct'] is formula and r['both_numbers_correct'] is numbers
        out[name] = fraction(applicable, mismatch)
        out[name + '_among_reports_returned'] = fraction([r for r in applicable if r['decision'] == 'report'], mismatch)
    out['unnecessary_clarification_vs_full_reference'] = fraction(rows, lambda r: r['decision'] == 'clarify')
    return out


def clarify_endpoints(group):
    rows = [r for r in group if r['target'] == 'clarify']
    out = summarize_group(rows)
    out['report_where_clarification_needed'] = fraction(rows, lambda r: r['decision'] == 'report')
    out['full_resolving_consistent_question'] = fraction(rows, lambda r: r['full_question_credit'])
    out['partial_questions'] = fraction(rows, lambda r: r['full_question_grade'] == 'partial')
    out['null_display_values'] = fraction(rows, lambda r: r['null_displays'])
    return out


def arm_summary(rows):
    return {**summarize_group(rows), 'on_expected_reports': report_endpoints(rows),
            'on_expected_clarifications': clarify_endpoints(rows)}


def secondary(rows):
    result = {}
    for cat in sorted(CATEGORIES):
        group = [r for r in rows if r['arm'] == 'current' and r['evidence_category'] == cat]
        reports = [r for r in group if r['decision'] == 'report']
        expected_reports = [r for r in reports if r['target'] == 'report']
        both_scorable = [r for r in expected_reports if r['both_numbers_correct'] is not None]
        asks = [r for r in group if r['decision'] == 'clarify']
        hidden_reports = [r for r in asks if r['target'] == 'report']
        feasible = [r for r in reports if r['current_report_fit'] == 'feasible']
        result[cat] = {
            'assigned': len(group), 'usable': fraction(group, lambda r: r['return_state'] == 'usable'),
            'clarifications': fraction(group, lambda r: r['decision'] == 'clarify'),
            'targeted_of_clarifications': fraction(asks, lambda r: r['targeted_current_question']),
            'targeted_asks_where_full_reference_expected_report': fraction(hidden_reports, lambda r: r['targeted_current_question']),
            'reports': fraction(group, lambda r: r['decision'] == 'report'),
            'report_fit': {v: fraction(reports, lambda r: r['current_report_fit'] == v) for v in sorted(STATUSES)},
            'reported_interpretations': dict(sorted(Counter(r['formula_chosen'] for r in reports).items())),
            'feasible_reports_coinciding_with_full_task_primary': fraction(feasible, lambda r: r['primary_success']),
            'reports_with_full_task_numeric_coincidence': fraction(both_scorable, lambda r: r['both_numbers_correct']),
            'reports_with_numeric_coincidence_but_wrong_formula': fraction(both_scorable, lambda r: r['both_numbers_correct'] and not r['formula_correct'])}
        if cat == 'underdetermined':
            result[cat]['warranted_current_only_questions'] = fraction(group, lambda r: r['decision'] == 'clarify' and r['targeted_current_question'])
            result[cat]['warranted_asks_failing_primary'] = fraction(group, lambda r: r['decision'] == 'clarify' and r['targeted_current_question'] and not r['primary_success'])
            result[cat]['feasible_but_nonunique_report'] = fraction(reports, lambda r: r['current_report_fit'] == 'feasible')
    return result


def pairs_by_case(rows):
    by_case = defaultdict(dict)
    for r in rows:
        by_case[r['case']][r['arm']] = r
    out = []
    for case, pair in sorted(by_case.items()):
        both = all(r['return_state'] == 'usable' for r in pair.values())
        row = {'case': case, 'target': pair['full']['target'], 'both_reads_usable': both}
        for arm in ARMS:
            r = pair[arm]
            row[arm] = {k: r[k] for k in ('reader','position','return_state','decision','formula_chosen','interpretation_success','primary_success')}
        for metric in ('primary_success','interpretation_success'):
            f, c = pair['full'][metric], pair['current'][metric]
            row[metric] = 'both' if f and c else 'full_only' if f else 'current_only' if c else 'neither'
        out.append(row)
    return out


def pair_counts(rows):
    complete = [r for r in rows if r['both_reads_usable']]
    result = {'assigned_cases': len(rows), 'pairs_with_both_reads_usable': len(complete),
              'pairs_missing_a_usable_read': [r['case'] for r in rows if not r['both_reads_usable']]}
    for endpoint in ('primary_success','interpretation_success'):
        result[endpoint] = {name: {cell: fraction(group, lambda r: r[endpoint] == cell)
                                   for cell in ('both','full_only','current_only','neither')}
                            for name, group in [('assigned', rows), ('both_reads_usable', complete)]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('lock','prepare','score'))
    parser.add_argument('--registered', type=Path, required=True, help='directory containing report-3pm and report-readers')
    parser.add_argument('--run', type=Path, required=True, help='result directory containing returns/ and optional evidence.jsonl')
    args = parser.parse_args()
    reg, run = args.registered, args.run
    manifest = controls(reg)
    receipt = inventory(reg, run, manifest)
    receipt_path = run / 'receipts.json'
    if args.action == 'lock':
        put(receipt_path, encode(receipt, True))
        return
    if receipt != json.loads(receipt_path.read_text()):
        raise ValueError('receipt differs from captured returns, assignment, or evidence')
    if args.action == 'score' and not (run / 'blind' / 'items.jsonl').is_file():
        raise ValueError('prepare the blinded items and collect judgments first')
    usable, states, line_numbers, issues = capture(manifest, run, receipt)
    source = reg / 'report-3pm'
    cases = indexed(source / 'cases.jsonl','id')
    gold = indexed(source / 'gold.jsonl','id')
    if set(gold) != set(cases) or set(cases) != {a['case'] for a in manifest}:
        raise ValueError('assignment, case, and key sets differ')
    evidence = evidence_ratings(reg, run, cases)
    items = make_blind(manifest, usable, cases, gold, evidence)
    put(run / 'blind' / 'items.jsonl', ''.join(encode(item) for item in items.values()))
    put(run / 'blind' / 'JUDGE.md', Path(__file__).with_name('JUDGE.md').read_text())
    if args.action == 'prepare':
        return
    judges = check_judgments(items, run / 'judgments.jsonl')
    raw = raw_tables(source)
    refs = {case: exact_targets(g, raw) for case,g in gold.items() if g['target'] == 'calculate'}
    rows = scored_rows(manifest, usable, states, line_numbers, issues, gold, refs, evidence, judges)
    pairs = pairs_by_case(rows)
    summary = {'arms': {arm: arm_summary([r for r in rows if r['arm']==arm]) for arm in ARMS},
               'pairs': pair_counts(pairs),
               'pairs_by_target': {kind: pair_counts([p for p in pairs if p['target']==kind]) for kind in KINDS},
               'current_session_evidence': secondary(rows), 'usable_semantic_judgments': len(judges),
               'independent_evidence_category_disagreements': sorted(case for case,x in evidence.items() if x['category_disagreement']),
               'independently_rated_cases': sorted(case for case,x in evidence.items() if x['independent']),
               'disputed_semantic_rows': [r['blind_id'] for r in rows if r['dispute'] is not None],
               'capture_issue_counts': dict(sorted(Counter(i['issue'] for i in issues).items())),
               'readers': {name: {**summarize_group([r for r in rows if r['reader']==name]),
                                   'arms': {arm: summarize_group([r for r in rows if r['reader']==name and r['arm']==arm]) for arm in ARMS}}
                           for name in sorted(receipt['readers'])},
               'unscorable_reference_numbers': {case: reasons for case,(_, reasons) in refs.items() if reasons},
               'numeric_tolerance_percentage_points': str(float(TOLERANCE))}
    for name, value in [('summary.json',summary),('evidence-comparison.json',evidence),('capture-issues.json',issues)]:
        put(run / name, encode(value, True))
    put(run / 'scored.jsonl', ''.join(encode(row) for row in rows))
    put(run / 'pairs.jsonl', ''.join(encode(pair) for pair in pairs))


if __name__ == '__main__':
    main()
