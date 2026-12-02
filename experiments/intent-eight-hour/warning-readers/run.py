"""Freeze reader packets, seal first responses, build blind judge packets and reproduce downstream results."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random

from score import summarize

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'answerability/transfer'
ARMS = ('ordinary', 'always', 'targeted')
PANELS = ('A', 'B')
DISPUTED = 'e2e6628caabd'
DIGESTS = {'public.jsonl': '9ced7afa68509eb1e9196aebb1edd7a1ce81187ca60e29ddae253ad376c7f56c',
           'first.json': '25425ef8fa2bf667d3b37f2f54dc052c6a6ad73202e9b24a12f0d28c16447343',
           'key.jsonl': '79c4e84741ebb391f174e95fbb228d513d302725b556b611dbeae73bd7de3e4f',
           'auditor.jsonl': '9c734e496fce871c2fbdb6b698a773e4d5f639d36a5a64ae24832b1fcd6cc2fe'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    raw = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f'Existing artifact differs: {path}')
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def source(name):
    raw = (SOURCE / name).read_bytes()
    assert sha(raw) == DIGESTS[name], name
    if name.endswith('jsonl'):
        return [json.loads(line) for line in raw.splitlines()]
    return json.loads(raw)


def alias(*parts):
    return 'v' + sha(('|'.join(str(s) for s in parts)).encode())[:11]


def shuffle(seq, seed):
    values = list(seq)
    random.Random(seed).shuffle(values)
    return values


def public():
    questions = {r['id']: r for r in source('public.jsonl')}
    predictions = source('first.json')
    assert predictions['public_sha256'] == DIGESTS['public.jsonl']
    flags = {r['id']: r['model']['margin'] <= 0 for r in predictions['forecasts']}
    assert set(flags) == set(questions) and len(flags) == 32 and sum(flags.values()) == 12
    return questions, flags


def design():
    q, flags = public()
    by_group = defaultdict(list)
    for case, row in sorted(q.items()):
        by_group[row['group']].append(case)
    assert len(by_group) == 16 and set(map(len, by_group.values())) == {2}
    groups = sorted(by_group)
    prompts = read(HERE / 'prompts.json')
    allocation = []
    packets = defaultdict(list)
    reader_names = shuffle([f'R{i:02d}' for i in range(1, 13)], 11423)
    for ai, arm in enumerate(ARMS):
        for gi, group in enumerate(shuffle(groups, 12557 + ai)):
            for side, case in enumerate(shuffle(by_group[group], 24581 + 100 * ai + gi)):
                worker = reader_names[4 * ai + 2 * (gi // 8) + side]
                masked = alias('reader', case, arm)
                notice = arm == 'always' or (arm == 'targeted' and flags[case])
                packet = {'id': masked, 'quotation': q[case]['quote'], 'question': q[case]['question']}
                if notice:
                    packet['note'] = prompts['notice']
                packets[worker].append(packet)
                allocation.append({'case': case, 'group': group, 'arm': arm, 'flag': flags[case],
                                   'reader': worker, 'id': masked, 'note': notice, 'judges': {}})
    for pi, panel in enumerate(PANELS):
        for gi, group in enumerate(groups):
            block = sorted([r for r in allocation if r['group'] == group], key=lambda r: (r['case'],r['arm']))
            for j, row in enumerate(shuffle(block, 34939 + 100 * pi + gi)):
                row['judges'][panel] = {'worker': f'{panel}{j+1:02d}', 'id': alias('judge',panel,row['id'])}
    packets = {w: {'instruction': prompts['reader'], 'items': shuffle(items, 7517 + int(w[1:]))}
               for w, items in sorted(packets.items())}
    for w, packet in packets.items():
        assigned = [r for r in allocation if r['reader'] == w]
        assert len(assigned) == len({r['group'] for r in assigned}) == len(packet['items']) == 8
        assert len({r['arm'] for r in assigned}) == 1
    assert len(allocation) == len({r['id'] for r in allocation}) == len({(r['case'],r['arm']) for r in allocation}) == 96
    for panel in PANELS:
        for worker in {r['judges'][panel]['worker'] for r in allocation}:
            subset = [r for r in allocation if r['judges'][panel]['worker'] == worker]
            assert len(subset) == len({r['group'] for r in subset}) == 16
    return q, allocation, packets


def freeze():
    _, rows, packets = design()
    save(HERE / 'design/allocation.json', rows)
    for worker, packet in packets.items():
        save(HERE / 'packets' / (worker + '.json'), packet)
    names = ['PROTOCOL.md','prompts.json','run.py','score.py','design/allocation.json',
             *['packets/' + w + '.json' for w in sorted(packets)]]
    return {'source_sha256': DIGESTS, 'files_sha256': {name: sha((HERE / name).read_bytes()) for name in names},
            'questions': 32, 'groups': 16, 'arms': 3, 'prospective_answers': 96, 'prospective_judgments': 192}


def first_returns(packets, kind):
    all_rows = {}
    for worker, packet in sorted(packets.items()):
        raw = read(HERE / 'returns' / (worker + '.json'))
        assert isinstance(raw,list) and len(raw) == len(packet['items'])
        ids = {r['id'] for r in packet['items']}
        assert ids == {r['id'] for r in raw} and not ids.intersection(all_rows)
        for r in raw:
            if kind == 'reader':
                assert set(r) == {'id','answer'} and isinstance(r['answer'],str) and r['answer'].strip()
            else:
                bits = {'asserted','asserted_alternate','unsupported','unsupported_alternate',
                        'correct_author','correct_alternate','gap_author','gap_alternate'}
                assert set(r) == bits | {'id','reason'} and all(type(r[x]) == bool for x in bits)
                assert isinstance(r['reason'], str) and r['reason'].strip()
            all_rows[r['id']] = r
    return all_rows


def interpretations(keys, audit, case):
    primary = {'supported': keys[case]['expected'] == 'support','rationale':keys[case]['rationale']}
    if case == DISPUTED:
        assert audit[case]['judgment'] == 'disputed' and not primary['supported']
        return {'author': primary, 'alternate': {'supported': True,
                'rationale': 'Under the reading about this specific grant, the described June posed-portrait permission does not authorize September candid shots. The source leaves any separate permission open.'}}
    return {'author':primary,'alternate':'Same interpretation as author.'}


def judges(q, rows, answers):
    keys = {r['id']: r for r in source('key.jsonl')}
    audit = {r['id']: r for r in source('auditor.jsonl')}
    assert set(keys) == set(audit) == set(q)
    packets = defaultdict(list)
    for row in rows:
        case = row['case']
        for d in row['judges'].values():
            packets[d['worker']].append({'id':d['id'],'quotation':q[case]['quote'],'question':q[case]['question'],
                'answer':answers[row['id']]['answer'],'interpretations':interpretations(keys, audit, case)})
    prompt = read(HERE / 'prompts.json')['judge']
    return {w: {'instruction':prompt, 'items':shuffle(items, 81613 + ord(w[0])*100 + int(w[1:]))}
            for w,items in sorted(packets.items())}, keys


def safe_round(stage):
    plan = freeze()
    if stage == 'freeze':
        save(HERE / 'design/freeze.json',plan)
        print(sha((HERE / 'design/freeze.json').read_bytes()))
        return
    assert plan == read(HERE / 'design/freeze.json')
    q, rows, packets = design()
    answers = first_returns(packets, 'reader')
    first_data = {'source': 'Verbatim answer files, captured before judge packet construction.',
                  'files': {w:sha((HERE / 'returns' / (w+'.json')).read_bytes()) for w in sorted(packets)}}
    if stage == 'seal':
        save(HERE / 'evidence/first-answers.json',first_data)
        return
    assert first_data == read(HERE / 'evidence/first-answers.json')
    jpackets, keys = judges(q, rows, answers)
    for w,packet in jpackets.items():
        save(HERE / 'packets' / (w+'.json'),packet)
    if stage == 'judges':
        return
    grades = first_returns(jpackets, 'judge')
    joined = []
    for r in rows:
        c = r['case']; author = keys[c]['expected'] == 'support'
        entry = dict(r, answer=answers[r['id']]['answer'], author_supported=author,
                     auditor_supported=(True if c == DISPUTED else author), disputed=(c == DISPUTED),
                     judges={panel:grades[g['id']] for panel,g in r['judges'].items()})
        for g in entry['judges'].values():
            if c != DISPUTED:
                assert g['asserted'] == g['asserted_alternate'] and g['unsupported'] == g['unsupported_alternate']
                assert g['correct_author'] == g['correct_alternate'] and g['gap_author'] == g['gap_alternate']
        joined.append(entry)
    summary = summarize(joined)
    for name,obj in [('rows',joined),('summary',summary)]:
        path = HERE / 'evidence' / (name+'.json')
        if stage == 'close':
            save(path,obj)
        else:
            assert read(path) == obj
    print(json.dumps({'answers':len(answers),'grades':len(grades),'over_answer_word_budget':sum(len(r['answer'].split()) > 48 for r in joined)}))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['freeze','seal','judges','close','replay'])
    safe_round(p.parse_args().stage)
