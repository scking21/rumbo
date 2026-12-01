"""Compare offline routing policies across explicit prices for reading a source."""
import argparse
import json
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(root, name):
    return json.loads((root / 'evidence' / f'{name}.json').read_bytes())


def policy_counts(rows, semantic, ids, strict):
    subset = [r for r in rows if r['id'] in ids]
    policies = {}
    full = {r['id']: r for r in semantic if r['id'] in ids}
    assert len(full) == len(ids)
    def source_correct(r):
        return r['score']['joint'] and (not strict or r['direct_attested'])
    policies['always full source'] = (sum(source_correct(r) for r in full.values()), len(full))
    for arm in sorted({r['arm'] for r in subset}):
        arm_rows = [r for r in subset if r['arm'] == arm]
        assert {r['id'] for r in arm_rows} == ids and len(arm_rows) == len(ids)
        reads = [r for r in arm_rows if r['actual'] == 'review']
        stable = [r for r in arm_rows if r['actual'] != 'review']
        def tool_correct(r):
            return r['joint'] and (not strict or r['direct_attested'])
        policies[f'{arm} alone'] = (sum(tool_correct(r) for r in arm_rows), 0)
        policies[f'{arm} with review'] = (sum(tool_correct(r) for r in stable)
                                        + sum(source_correct(full[r['id']]) for r in reads), len(reads))
    return policies


def best(policies, cost):
    values = {k: correct - cost * reads for k, (correct, reads) in policies.items()}
    return sorted(k for k,v in values.items() if v == max(values.values()))


def frontier(policies):
    points = {Fraction(0), Fraction(1)}
    for a, n in policies.values():
        for b, m in policies.values():
            if n != m:
                point = Fraction(a-b, n-m)
                if 0 < point < 1:
                    points.add(point)
    ordered = sorted(points)
    segments = []
    for low, high in zip(ordered, ordered[1:]):
        winners = best(policies, (low+high)/2)
        if segments and segments[-1]['winners'] == winners:
            segments[-1]['until'] = str(high)
        else:
            segments.append({'from':str(low), 'until':str(high), 'winners':winners})
    edges = sorted({Fraction(a[key]) for a in segments for key in ('from','until')})
    return {'open_intervals':segments,'boundary_ties':{str(x):best(policies,x) for x in edges}}


def compute(root):
    rows = [r for r in read(root,'judgments') if r['suite']=='hidden']
    sem = read(root,'semantic')['judgments']
    groups = read(root,'escalation')['group_by_id']
    ids=set(groups)
    assert len(ids)==40 and len(set(groups.values()))==22
    reasons={}
    for arm in ('v2','broad','parameter'):
        rr=[r for r in rows if r['arm']==arm]
        reasons[arm]={'unsupported_reports':sum(r['gold']!='report' and r['actual']=='report' for r in rr),
                      'avoidable_reviews':sum(r['gold']=='report' and r['actual']=='review' for r in rr)}
    response={'case_count':len(ids),'direct_error_types':reasons}
    for name, strict in [('semantic',False),('whole_turn',True)]:
        policies=policy_counts(rows,sem,ids,strict)
        leaving={}
        for group in sorted(set(groups.values())):
            rest={k for k,v in groups.items() if v!=group}
            leaving[group]=frontier(policy_counts(rows,sem,rest,strict))
        response[name]={'correct_and_reads':policies, 'frontier':frontier(policies),
                        'leave_one_source_situation_out':leaving}
    return response


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=HERE.parent/'parameter')
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    out=json.dumps(compute(args.source),sort_keys=True,indent=2)+'\n'
    if args.verify:
        assert (HERE/'results.json').read_text()==out
        print('Verified both endpoints, all seven policies, and 22 leave-one-situation-out comparisons.')
    else:
        print(out,end='')
