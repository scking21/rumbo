"""Verify frozen packets and score closed native submissions without running models."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from prepare import HERE, DOMAINS, build, canonical, digest, pretty

STATUSES = ('absent_packet', 'invalid_packet', 'missing_key', 'duplicate_key', 'invalid_schema', 'incorrect_value', 'exact')
SOURCES = {d: f'{d}-followup/sealed/holdout.json' for d in DOMAINS}
SOFTWARE = {'topk': 'topk-followup/predictions.jsonl', 'recurrence': 'recurrence-followup/scored/predictions.json'}


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def strict_load(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate JSON object member')
            result[key] = value
        return result

    def reject(value):
        raise ValueError(f'non-finite JSON value {value}')

    return json.loads(data, object_pairs_hook=unique, parse_constant=reject)


def checked_bytes(path, expected):
    raw = path.read_bytes()
    check(digest(raw) == expected, f'digest mismatch for {path}')
    return raw


def same(left, right):
    return canonical(left) == canonical(right)


def valid_date(value):
    if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def valid_answer(domain, answer):
    if not isinstance(answer, dict):
        return False
    action = answer.get('action')
    if domain == 'topk':
        if action == 'report_shortfall':
            return set(answer) == {'action', 'required', 'available'} and all(type(answer[k]) is int for k in ('required', 'available'))
        if action not in ('select', 'ask_tie'):
            return False
        field = 'ids'
    else:
        if action == 'clarify':
            return set(answer) == {'action'}
        if action != 'list':
            return False
        field = 'dates'
    if set(answer) != {'action', field} or not isinstance(answer[field], list):
        return False
    return all(isinstance(x, str) and (field != 'dates' or valid_date(x)) for x in answer[field])


def parse_return(raw, assigned):
    indexed = defaultdict(list)
    anomalies = []
    if raw is None:
        return 'absent_packet', indexed, anomalies
    try:
        value = strict_load(raw)
        if not isinstance(value, list):
            raise ValueError('non-array root')
    except (UnicodeError, ValueError) as error:
        return 'invalid_packet', indexed, [str(error)]
    for i, row in enumerate(value):
        key = row.get('key') if isinstance(row, dict) else None
        if not isinstance(key, str) or key not in assigned:
            anomalies.append(f'unassignable entry at array offset {i}')
        else:
            indexed[key].append(row)
    return None, indexed, anomalies


def score_row(domain, packet_error, rows, reference):
    if packet_error:
        return packet_error
    if not rows:
        return 'missing_key'
    if len(rows) != 1:
        return 'duplicate_key'
    row = rows[0]
    if set(row) != {'key', 'answer'} or not valid_answer(domain, row['answer']):
        return 'invalid_schema'
    return 'exact' if same(row['answer'], reference) else 'incorrect_value'


def software_rows(domain, transfer, source, commitments):
    filename = SOFTWARE[domain]
    raw = checked_bytes(transfer / filename, commitments[filename])
    items = [strict_load(x) for x in raw.splitlines()] if domain == 'topk' else strict_load(raw)
    check(len(items) == len(source), f'{domain} software count differs from reference')
    keyed = {r['item'] if domain == 'topk' else r['id']: r for r in items}
    out = []
    for i, ref in enumerate(source):
        item = keyed[i + 1 if domain == 'topk' else ref['id']]
        check(same(item['gold'], ref['gold']), f'{domain} software reference mismatch at {i}')
        if domain == 'topk':
            check(item['request'] == ref['case']['request'], f'board text mismatch at {i}')
            predictions = {name: entry['prediction'] for name, entry in item['results'].items()}
            logged = {name: entry['exact'] for name, entry in item['results'].items()}
        else:
            check(same(item['case'], ref['case']), f'recurrence case mismatch at {i}')
            predictions = item['predictions']
            logged = item['exact']
        hits = {name: same(value, ref['gold']) for name, value in predictions.items()}
        check(same(hits, logged), f'{domain} software exact flag mismatch at {i}')
        out.append(hits)
    return out


def describe(rows):
    counts = Counter(r['status'] for r in rows)
    total = len(rows)
    return {
        'allocated': total,
        'key_submitted': sum(r['submissions_for_key'] > 0 for r in rows),
        'key_submitted_once': sum(r['submissions_for_key'] == 1 for r in rows),
        'schema_valid': counts['exact'] + counts['incorrect_value'],
        'exact': counts['exact'],
        'status_counts': {name: counts[name] for name in STATUSES},
    }


def matched(rows):
    names = rows[0]['software_exact']
    results = {}
    for name in names:
        counts = Counter((r['status'] == 'exact', r['software_exact'][name]) for r in rows)
        results[name] = {'allocated': len(rows), 'native_exact': counts[True, True] + counts[True, False],
                         'software_exact': counts[True, True] + counts[False, True], 'both_exact': counts[True, True],
                         'native_only': counts[True, False], 'software_only': counts[False, True], 'neither': counts[False, False]}
    return results


def process(transfer):
    registration = strict_load((HERE / 'registration.json').read_bytes())
    for name, sha in registration['files'].items():
        checked_bytes(HERE / name, sha)
    commit = strict_load((HERE / 'commitments.json').read_bytes())
    mapping = strict_load(checked_bytes(HERE / 'private/mapping.json', commit['mapping_sha256']))
    closure = strict_load((HERE / 'closure.json').read_bytes())
    comparators = strict_load((HERE / 'comparators.json').read_bytes())['files']
    check(set(commit['packet_sha256']) == set(closure['submissions']), 'closure missing packet')
    ledger = []
    anomalies = {}
    summaries = {'packets': {}, 'domains': {}, 'matched_frozen_software': {}}
    for domain in DOMAINS:
        source_file = transfer / SOURCES[domain]
        source = strict_load(checked_bytes(source_file, commit['source_sha256'][domain]))
        packets, rebuilt_mapping = build(domain, source_file)
        check(same(rebuilt_mapping, [r for r in mapping if r['packet'] in packets]), 'mapping replay mismatch')
        software = software_rows(domain, transfer, source, comparators)
        domain_rows = []
        for name, packet in packets.items():
            packet_bytes = checked_bytes(HERE / 'packets' / f'{name}.json', commit['packet_sha256'][name])
            check(pretty(packet) == packet_bytes, f'packet reconstruction mismatch for {name}')
            returned = HERE / 'returns' / f'{name}.json'
            receipt = closure['submissions'][name]
            if receipt['sha256'] is None:
                check(not returned.exists(), f'unregistered return for {name}')
                raw = None
            else:
                raw = checked_bytes(returned, receipt['sha256'])
                check(len(raw) == receipt['bytes'], f'wrong byte count for {name}')
            allocated = [r for r in mapping if r['packet'] == name]
            error, submissions, anomalies[name] = parse_return(raw, {r['key'] for r in allocated})
            packet_rows = []
            for allocation in allocated:
                key = allocation['key']
                index = allocation['source_index']
                reference = source[index]['gold']
                check(valid_answer(domain, reference), f'invalid gold shape {name} {key}')
                rows = submissions.get(key, [])
                packet_rows.append({**allocation, 'domain': domain, 'reader': receipt['reader'], 'gold': reference,
                                    'native_answer': rows[0].get('answer') if len(rows) == 1 else None,
                                    'submissions_for_key': len(rows), 'status': score_row(domain, error, rows, reference),
                                    'software_exact': software[index]})
            summaries['packets'][name] = describe(packet_rows)
            domain_rows.extend(packet_rows)
        summaries['domains'][domain] = describe(domain_rows)
        summaries['matched_frozen_software'][domain] = matched(domain_rows)
        ledger.extend(domain_rows)
    summaries['pooled'] = describe(ledger)
    summaries['packet_anomalies'] = anomalies
    summaries['reader_description'] = closure['reader_description']
    return {'summary.json': pretty(summaries), 'ledger.jsonl': b''.join(canonical(r) + b'\n' for r in ledger)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--transfer', type=Path, default=HERE.parent, help='parent directory with topk-followup/ and recurrence-followup/')
    parser.add_argument('--write', action='store_true', help='write generated artifacts, default verifies stored bytes')
    args = parser.parse_args()
    for name, data in process(args.transfer).items():
        path = HERE / name
        if args.write:
            path.write_bytes(data)
        else:
            check(path.read_bytes() == data, f'stored result diverged for {name}')
        print(f'{digest(data)}  {name}')


if __name__ == '__main__':
    main()
