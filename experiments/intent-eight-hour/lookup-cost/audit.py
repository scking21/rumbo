"""Verify the timing ledger, rebuild the estimates and compare known outputs to independent prior receipts."""
import argparse
from collections import Counter
import gzip
import importlib.util
from hashlib import sha256
import json
from pathlib import Path

from analyze import analyze, load

HERE = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_bytes())


def json_lines(path):
    if path.suffix == '.gz':
        with gzip.open(path, 'rb') as stream:
            return [json.loads(line) for line in stream]
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same_output(actual, previous):
    return all(actual[k] == previous[k] for k in ('stdout', 'stderr', 'rc'))


def prior_returns(displays):
    study = HERE.parent
    by_case = {(r['condition'], r['case']): r for r in displays}
    counts = Counter()
    spec = importlib.util.spec_from_file_location('frozen_pressure', study / 'budget-pressure/pressure.py')
    pressure = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pressure)
    for task in json_lines(study / 'budget-pressure/questions.jsonl'):
        for condition, size, position, language in [('quoted', 1, 0, 'disjoint'), ('pointer', 1, 0, 'disjoint'),
                                                     ('crowded', 4, 1, 'shared')]:
            display = by_case[condition,task['id']]
            cell = (task['id'], size, position, language, 'commitment', display['budget'])
            record = pressure.render_record(task, cell)
            expected = pressure.sha(pressure.encode(record))
            require(display['record_sha256'] == expected, 'Bank fixture differs from the pressure generator')
            counts['same_pressure_record_bytes'] += 1
    for item in json_lines(study / 'lookup-evaluation/evidence/returns.jsonl'):
        for old, arm in [('shipped', 'base'), ('candidate', 'candidate')]:
            for surface in ('Claude', 'Codex'):
                previous = item['arms'][old][surface]['events'][0]
                require(same_output(by_case['quoted', item['id']][arm], previous), 'Prior full quote changed')
                counts['known_single_quote_matches'] += 1
    for folder, old, arm in [('baseline', 'main', 'base'), ('candidate', 'candidate', 'candidate')]:
        path = study / 'product/benchmark' / folder / 'events.jsonl.gz'
        for event in json_lines(path):
            key = 'trigger', event['case'].split('/')[-1]
            if key in by_case and event['arm'] == old and '--question' in event['argv']:
                require(same_output(by_case[key][arm], event), 'Prior positive-control output changed')
                counts['known_trigger_matches'] += 1
    require(counts == {'known_single_quote_matches': 192, 'known_trigger_matches': 28,
                       'same_pressure_record_bytes': 144}, 'Incomplete prior receipts')
    return counts


def audit(folder):
    receipt = read_json(folder / 'receipt.json')
    for name, expected in receipt['output_sha256'].items():
        require(sha256((folder / name).read_bytes()).hexdigest() == expected, f'Changed artifact: {name}')
    require(sha256((HERE / 'bench.py').read_bytes()).hexdigest() == receipt['driver_sha256'], 'Driver changed')
    pairs = load(folder / 'pairs.jsonl.gz')
    expected_pairs = {'cold_init': 96, 'cold_cli': 604, 'warm_lookup': 1208, 'warm_renderer': 1208}
    require(Counter(p['phase'] for p in pairs) == expected_pairs, 'Unexpected measured sample size')
    previous_start = -1
    shapes = Counter()
    first_arm = Counter()
    for index, pair in enumerate(pairs):
        require(pair['index'] == index, 'Timing ledger is out of order')
        for arm in (pair['first'], 'candidate' if pair['first'] == 'base' else 'base'):
            timing = pair[arm]
            require(timing['start_utc_ns'] > previous_start and timing['wall_ns'] > 0, 'Invalid timing order')
            previous_start = timing['start_utc_ns']
        first_arm[pair['phase'],pair['condition'],pair['group'],pair['case'],pair['first']] += 1
    require(all(n == first_arm[phase,condition,group,case,'candidate' if arm == 'base' else 'base']
                for (phase,condition,group,case,arm),n in first_arm.items()), 'Unbalanced first arm')
    summary = analyze(pairs)
    require(summary == read_json(folder / 'summary.json'), 'Summary cannot be reproduced from stored timings')
    displays = json_lines(folder / 'displays.jsonl.gz')
    for row in displays:
        shape = (row['condition'], row['candidate']['full'], row['candidate']['pointer'], row['candidate']['reviews'])
        shapes[shape] += 1
    expected_shapes = {('quoted', 1, 0, 0): 48, ('pointer', 0, 1, 0): 48,
                       ('crowded', 4, 0, 0): 48, ('trigger', 1, 0, 1): 7}
    require(shapes == expected_shapes, 'Archived fixture shapes changed')
    return {'saved_pairs_verified': len(pairs), 'unique_displays_per_arm': len(displays),
            'summary_identical': True, 'balanced_first_arm_in_every_cell': True,
            'cross_study_output_matches': prior_returns(displays),
            'implementation_sha256': {name: sha256((HERE / name).read_bytes()).hexdigest()
                                      for name in ('bench.py', 'analyze.py', 'audit.py')}}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('evidence', type=Path, nargs='?', default=HERE / 'evidence')
    print(json.dumps(audit(ap.parse_args().evidence), indent=2, sort_keys=True))
