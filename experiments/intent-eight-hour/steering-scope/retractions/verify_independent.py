#!/usr/bin/env python3
"""Independent exhaustive replay using symbolic job/owner terms and last-write queries."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations, product
from pathlib import Path


JOBS = range(3)
# Nonnegative terms read a pre-operation job. A negative term is a constant owner.
IDENTITY = tuple(JOBS)
ENDPOINTS = ('field_repair', 'concrete_retention', 'rule_retention')
METHODS = ('entire_original_board', 'reset_first_field', 'changed_cells',
           'later_targeted_values', 'replay_meanings')
CLASSES = ('reaffirmation', 'three_meanings', 'derived_owner', 'common_outcome')


def symbol_action(name, targets, substitutions):
    terms = tuple(substitutions.get(job, job) for job in JOBS)
    return name, tuple(targets), terms


def alphabet():
    sets = [symbol_action(('set', j, v), (j,), {j: ~v}) for j in JOBS for v in JOBS]
    copies = [symbol_action(('copy', target, source), (target,), {target: source})
              for target in JOBS for source in JOBS if target != source]
    swaps = [symbol_action(('swap', a, b), (a, b), {a: b, b: a})
             for a, b in combinations(JOBS, 2)]
    return sets, sets + copies + swaps


def compose(outer, inner):
    return tuple(inner[term] if term >= 0 else term for term in outer)


def evaluate(terms, board):
    return tuple(board[term] if term >= 0 else ~term for term in terms)


def direct_execute(name, board):
    kind, dest, arg = name
    if kind == 'set':
        writes = {dest: arg}
    elif kind == 'copy':
        writes = {dest: board[arg]}
    else:
        writes = {dest: board[arg], arg: board[dest]}
    return tuple(writes.get(j, board[j]) for j in JOBS)


def field_reset(board, field, owner):
    return tuple(owner if j == field else board[j] for j in JOBS)


def compact(obj):
    return json.dumps(obj, ensure_ascii=True, separators=(',', ':'), sort_keys=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def class_for(first_job, second, third, states, gold, changed):
    field, concrete, rule = gold
    original, after_first, after_second, final = states
    ops = (second, third)
    reaffirmed = any(op[0] == ('set', first_job, previous[first_job])
                     for op, previous in zip(ops, (after_first, after_second)))
    distinct = len(set(gold))
    if reaffirmed and concrete != changed and concrete == rule and concrete != field:
        return 'reaffirmation'
    if distinct == 3:
        return 'three_meanings'
    if concrete != rule and any(op[0][0] in ('copy', 'swap') for op in ops):
        return 'derived_owner'
    if distinct == 1 and concrete != final and all(first_job not in op[1] for op in ops):
        return 'common_outcome'
    return None


def run():
    sets, operations = alphabet()
    slate = {ep: {method: {'full_board_exact': 0, 'wrong_owner_cells': 0,
                           'wrong_by_job': [0, 0, 0]}
                  for method in METHODS} for ep in ENDPOINTS}
    partitions = Counter()
    distinct_counts = Counter()
    observation_labels = defaultdict(lambda: [Counter() for _ in ENDPOINTS])
    first_label_id = defaultdict(lambda: [dict() for _ in ENDPOINTS])
    first_misses = {f'{e}/{m}': None for e in ENDPOINTS for m in METHODS}
    class_cases = {name: [] for name in CLASSES}
    first_trace = None
    total = 0
    stream_hash = hashlib.sha256()
    for original in product(JOBS, repeat=3):
        for name, _, first_expr in sets:
            _, field, new_owner = name
            if original[field] == new_owner:
                continue
            after_first = evaluate(first_expr, original)
            for second, third in product(operations, repeat=2):
                after_second = evaluate(second[2], after_first)
                final = evaluate(third[2], after_second)
                states = (original, after_first, after_second, final)
                # Independently derive gold by querying last declared writer and by
                # substituting symbolic reading terms before observing original values.
                field_gold = tuple(original[j] if j == field else final[j] for j in JOBS)
                concrete = tuple(final[j] if j in third[1] else
                                 after_second[j] if j in second[1] else original[j] for j in JOBS)
                rule = evaluate(compose(third[2], second[2]), original)
                gold = (field_gold, concrete, rule)
                changed = list(original)
                targeted = list(original)
                for op, before, after in zip((second, third), states[1:3], states[2:4]):
                    assert after == direct_execute(op[0], before)
                    for j in JOBS:
                        if before[j] != after[j]:
                            changed[j] = after[j]
                    for j in op[1]:
                        targeted[j] = after[j]
                methods = (original, field_reset(final, field, original[field]), tuple(changed),
                           tuple(targeted), direct_execute(third[0], direct_execute(second[0], original)))
                key = (original, name, second[0], third[0])
                record = {'id': key, 'states': states, 'gold': dict(zip(ENDPOINTS, gold)),
                          'methods': dict(zip(METHODS, methods))}
                if first_trace is None:
                    first_trace = record
                observation = (original, name, after_first, after_second, final)
                for ei, (ep, truth) in enumerate(zip(ENDPOINTS, gold)):
                    observation_labels[observation][ei][truth] += 1
                    firsts = first_label_id[observation][ei]
                    if truth not in firsts or key < firsts[truth]:
                        firsts[truth] = key
                    for method, pred in zip(METHODS, methods):
                        tally = slate[ep][method]
                        tally['full_board_exact'] += int(pred == truth)
                        for j in JOBS:
                            if pred[j] != truth[j]:
                                tally['wrong_by_job'][j] += 1
                                tally['wrong_owner_cells'] += 1
                        miss_key = f'{ep}/{method}'
                        if pred != truth and first_misses[miss_key] is None:
                            first_misses[miss_key] = record
                eq = (gold[0] == gold[1], gold[0] == gold[2], gold[1] == gold[2])
                partitions[''.join('1' if value else '0' for value in eq)] += 1
                distinct_counts[str(len(set(gold)))] += 1
                category = class_for(field, second, third, states, gold, tuple(changed))
                if category:
                    class_cases[category].append((digest(compact(key).encode()), original, record))
                stream_hash.update((compact(record) + '\n').encode())
                total += 1
    ceilings = {}
    for ei, endpoint in enumerate(ENDPOINTS):
        ceiling = 0
        conflict_classes = 0
        conflict_traces = 0
        minimal = None
        for observation, histograms in observation_labels.items():
            counts = histograms[ei]
            ceiling += max(counts.values())
            if len(counts) > 1:
                conflict_classes += 1
                conflict_traces += sum(counts.values())
                choices = sorted((case_id, label) for label, case_id in first_label_id[observation][ei].items())
                labels = tuple(choices[:2])
                if minimal is None or labels < minimal[0]:
                    minimal = labels, observation, sorted(counts.items())
        ceilings[endpoint] = {'observation_classes': len(observation_labels),
                              'conflicting_classes': conflict_classes, 'traces_in_conflicts': conflict_traces,
                              'oracle_exact': ceiling, 'minimal_collision': minimal}
    bank = {}
    for name in CLASSES:
        candidates = sorted(class_cases[name], key=lambda item: item[0])
        selected = []
        if candidates:
            selected.append(candidates[0])
            rest = [c for c in candidates[1:] if c[1] != candidates[0][1]] or candidates[1:]
            selected += rest[:1]
        bank[name] = {'eligible_traces': len(candidates), 'eligible_boards': len({c[1] for c in candidates}),
                      'selected': [{'case_identity_sha256': h, **r} for h, _, r in selected]}
    return {'format': 1, 'total': total, 'scores': slate, 'observation': ceilings,
            'endpoint_equality_signature_order': ['field=concrete', 'field=rule', 'concrete=rule'],
            'signatures': dict(sorted(partitions.items())), 'distinct_outcomes': dict(sorted(distinct_counts.items())),
            'first_trace': first_trace, 'first_method_misses': first_misses, 'stress_bank': bank,
            'ordered_stream_sha256': stream_hash.hexdigest(),
            'encoding': 'Compact ASCII JSON + LF per sorted-key complete record. Inputs and output cells are zero-indexed. Enumerate boards lexicographically, then job and owner sets, then ordered pairs of sets, copies sorted by target/source, swaps sorted by pair. Stress identity is compact JSON [board,first,second,third] without LF; operations are [verb,destination,argument]. Collisions minimize the pair of differing-label case identities lexicographically.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='save the exhaustive result; default checks the saved result')
    arguments = parser.parse_args()
    path = Path(__file__).resolve().parent / 'evidence' / 'independent.json'
    result = run()
    data = (json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2) + '\n').encode()
    if arguments.write:
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    else:
        assert data == path.read_bytes(), 'exhaustive replay disagrees with saved evidence'
    print(f"{result['total']} traces; evidence {digest(data)}; stream {result['ordered_stream_sha256']}")


if __name__ == '__main__':
    main()
