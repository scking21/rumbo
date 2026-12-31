"""Replay offline. Default verifies committed outcomes; --write updates derived outputs only."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from editors import decode, edit, Unresolved
from transport import apply, equal, PatchError, pointer, read, tokens

ROOT = Path(__file__).resolve().parent
METHODS = ('snapshot', 'live', 'anchored')
MISSING = object()


def load(name):
    return json.loads((ROOT / name).read_text())


def changes(before, after, path=()):
    if equal(before, after):
        return []
    out = []
    if isinstance(before, dict) and isinstance(after, dict):
        keys = sorted(before.keys() | after.keys())
    elif isinstance(before, list) and isinstance(after, list):
        keys = range(max(len(before), len(after)))
    else:
        return [{'path':pointer(*path), 'before':before, 'after':after}]
    for key in keys:
        if (key in before if isinstance(before, dict) else key < len(before)):
            a = before[key]
        else:
            a = MISSING
        if (key in after if isinstance(after, dict) else key < len(after)):
            b = after[key]
        else:
            b = MISSING
        if a is MISSING:
            out.append({'path':pointer(*path,key), 'added':b})
        elif b is MISSING:
            out.append({'path':pointer(*path,key), 'removed':a})
        else:
            out += changes(a, b, (*path,key))
    return out


def wanted(current, expected):
    ops = [{'op':'replace','path':e['path'],'value':e['value']} for e in expected if e['action']=='apply']
    return apply(current, ops)


def unique_position(source, target, entry, alternate):
    # Gold paths address the current document. Track identity in the *output* even if the
    # writer restores an outdated list order or physical storage key.
    for key in ['id',alternate]:
        value = entry.get(key)
        if value is None:
            continue
        if sum(e.get(key) == value for e in source) != 1:
            continue
        matches = [i for i,e in enumerate(target) if e.get(key)==value]
        if len(matches)==1:
            return matches[0]
        return None
    return None


def resulting_cell(current, output, path):
    _, row, key = tokens(path)
    r = unique_position(current['rows'], output['rows'], current['rows'][int(row)], 'title')
    cols = [c for c in current['columns'] if c['key'] == key]
    if r is None or len(cols) != 1:
        return None
    c = unique_position(current['columns'], output['columns'], cols[0], 'key')
    if c is None:
        return None
    return pointer('rows',r,output['columns'][c]['key'])


def target_kept(current, output, gold):
    path = resulting_cell(current, output, gold['path'])
    if path is None:
        return False
    try:
        return equal(read(output,path), gold['value'])
    except PatchError:
        return False


def collateral(current, output, gold):
    # Mask the authorized leaf at its current pointer, then compare all other structure.
    allowed = {e['path'] for e in gold if e['action']=='apply'}
    return [d for d in changes(current, output) if d['path'] not in allowed]


def fingerprint(value):
    data = json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()


def step(method, words, view, current):
    action, out, trace = edit(method, words, deepcopy(view), deepcopy(current))
    return out, dict(action=action, trace=trace, diff=changes(current,out), after_sha256=fingerprint(out))


def grade_single(method, case, view, current):
    gold = case['expected']
    actionable = gold['action']=='apply'
    out, run = step(method, case['request'], view, current)
    has_target = run['action']=='apply' and actionable and target_kept(current,out,gold)
    exact = run['action']==gold['action'] and equal(out,wanted(current,[gold]))
    independent = collateral(current,out,[gold])
    try:
        decode(case['request'])
        understood = True
    except Unresolved:
        understood = False
    return dict(id=case['id'], method=method, split=case['split'], expected=gold,
                request=case['request'], parse_ok=understood, **run, target_ok=bool(has_target) if actionable else None,
                collateral_paths=[d['path'] for d in independent], exact=exact)


def grade_pair(method, case, view, current):
    expected = case['expected']
    assert expected[0]['path'] != expected[1]['path']
    goal = wanted(current, expected)
    outputs, runs = [], []
    for order in [[0,1],[1,0]]:
        out = current
        steps = []
        for i in order:
            out, run = step(method,case['requests'][i],view,out)
            steps.append(run)
        exact = equal(out,goal) and all(s['action']=='apply' for s in steps)
        outputs.append(out)
        runs.append(dict(order=order,steps=steps,exact=exact,
                         target_values=[target_kept(current,out,g) for g in expected],
                         final_collateral_paths=[d['path'] for d in collateral(current,out,expected)]))
    return dict(id=case['id'], method=method,requests=case['requests'],expected=expected,
                runs=runs,commutes=equal(*outputs),both_orders_exact=all(r['exact'] for r in runs))


def transport_cases():
    rows = []
    source = load('upstream/tests.json')
    for i, case in enumerate(source):
        patch = case.get('patch')
        if (case.get('disabled') or not isinstance(patch,list)
                or not ('expected' in case or 'error' in case)
                or not all(op.get('op') in ['test','replace'] for op in patch)):
            continue
        try:
            value = apply(case['doc'],patch)
            ok = 'expected' in case and equal(value,case['expected'])
            outcome = {'value':value}
        except PatchError as e:
            ok = 'error' in case
            outcome = {'error':str(e)}
        rows.append(dict(index=i,ok=ok,**outcome))
    return dict(source_count=len(source),rows=rows)


def summary(singles,pairs,transport):
    table={}
    for split in ['development','heldout','independent']:
        table[split]={}
        for method in METHODS:
            rows = [r for r in singles if r['method']==method and r['split']==split]
            edits = [r for r in rows if r['expected']['action']=='apply']
            blocks = [r for r in rows if r['expected']['action']=='clarify']
            table[split][method] = dict(n=len(rows), actionable=len(edits), target=sum(r['target_ok'] for r in edits),
                                       exact=sum(r['exact'] for r in rows), collateral=sum(bool(r['collateral_paths']) for r in rows),
                                       blocked=len(blocks), correct_block=sum(r['exact'] for r in blocks),
                                       needless_clarify=sum(r['action']=='clarify' for r in edits), parsed=sum(r['parse_ok'] for r in rows))
    table['pairs']={}
    for method in METHODS:
        rows=[r for r in pairs if r['method']==method]
        table['pairs'][method]=dict(n=len(rows),commutes=sum(r['commutes'] for r in rows),
                                    both_exact=sum(r['both_orders_exact'] for r in rows),
                                    exact_orders=sum(run['exact'] for r in rows for run in r['runs']),
                                    orders_with_collateral=sum(bool(run['final_collateral_paths']) for r in rows for run in r['runs']))
    table['transport'] = dict(source=transport['source_count'],eligible=len(transport['rows']),passed=sum(r['ok'] for r in transport['rows']))
    return table


def validate_freeze():
    for manifest in ['FROZEN.sha256','EDITORS.sha256','BLIND.sha256']:
        for line in (ROOT/manifest).read_text().splitlines():
            expected, name = line.split(None,1)
            actual = hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
            if actual != expected:
                raise SystemExit(f'{manifest} disagrees with {name}')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    args=p.parse_args()
    validate_freeze()
    f=load('fixtures.json')
    docs=f['documents']
    singles=[]
    for c in f['single']:
        for m in METHODS:
            singles.append(grade_single(m,c,docs[c['view']],docs[c['current']]))
    for c in load('blind.json'):
        for m in METHODS:
            singles.append(grade_single(m,{**c,'split':'independent'},c['view'],c['current']))
    pairs=[grade_pair(m,c,docs[c['view']],docs[c['current']]) for c in f['pairs'] for m in METHODS]
    trans=transport_cases()
    metrics=summary(singles,pairs,trans)
    records={'single.jsonl':singles,'pairs.jsonl':pairs,'transport.jsonl':trans['rows']}
    outputs={file:''.join(json.dumps(row,sort_keys=True,ensure_ascii=False)+'\n' for row in rows) for file,rows in records.items()}
    outputs['summary.json']=json.dumps(metrics,indent=2)+'\n'
    for name, content in outputs.items():
        path=ROOT/'results'/name
        if args.write:
            path.parent.mkdir(exist_ok=True)
            path.write_text(content)
        elif not path.exists() or path.read_text()!=content:
            raise SystemExit(f'replay differs from {path}')
    print(json.dumps(metrics,indent=2))


if __name__=='__main__':
    main()
