"""Compare two independent seed runs and the case families within each lane."""
import argparse
import json
from pathlib import Path

CELLS = ('both_correct', 'baseline_only', 'candidate_only', 'both_wrong')

def counts(lane):
    paired = [lane[label] for label in CELLS]
    observed = [sum(row[i] for row in lane['slices'].values()) for i in range(4)]
    if observed != paired or sum(paired) != lane['trials'] or not all(
        len(row) == 4 and all(type(n) is int and n >= 0 for n in row) and sum(row)>0
        for row in lane['slices'].values()
    ):
        raise ValueError('Paired cells or family counts do not match the lane totals')
    return paired

def gap(row):
    return 100.0 * (row[2] - row[1]) / sum(row)

def sign(value):
    return (value > 0) - (value < 0)

def compare(earlier, later):
    if earlier['source_commit'] != later['source_commit']:
        raise ValueError('The runs must use identical implementations')
    if set(earlier['lanes']) != set(later['lanes']):
        raise ValueError('Different lane inventories')
    result = {}
    for name, first in sorted(earlier['lanes'].items()):
        second = later['lanes'][name]
        if not (first['next_seed'] <= second['first_seed'] or second['next_seed'] <= first['first_seed']):
            raise ValueError(f'Overlapping seed intervals in {name}')
        a, b = counts(first), counts(second)
        old, new = first['slices'], second['slices']
        if set(old) != set(new):
            raise ValueError(f'Case family inventory changed in {name}')
        families = {k:{'earlier_gap_pp':gap(old[k]), 'later_gap_pp':gap(new[k]),
                       'earlier_baseline_only':old[k][1], 'later_baseline_only':new[k][1],
                       'earlier_count':sum(old[k]),'later_count':sum(new[k])}
                    for k in sorted(new)}
        loss = [k for k in families if gap(old[k]) < 0 and gap(new[k]) < 0]
        minimum = min(families, key=lambda k: (gap(new[k]), k))
        result[name] = {'earlier_trials':sum(a),'later_trials':sum(b),
                        'earlier_gap_pp':gap(a),'later_gap_pp':gap(b),
                        'earlier_sign':sign(a[2]-a[1]),'later_sign':sign(b[2]-b[1]),
                        'earlier_macro_family_gap_pp':sum(gap(x) for x in old.values())/len(old),
                        'later_macro_family_gap_pp':sum(gap(x) for x in new.values())/len(new),
                        'earlier_baseline_only':a[1],'later_baseline_only':b[1],
                        'negative_families_in_both':loss,'lowest_later_family':minimum,
                        'families':families}
    return {'source':earlier['source_commit'],'earlier_attempt':earlier['attempt'],'later_attempt':later['attempt'],
            'lanes':result,'same_sign':sum(r['earlier_sign']==r['later_sign'] for r in result.values()),
            'positive_both':sum(min(r['earlier_sign'],r['later_sign'])>0 for r in result.values()),
            'negative_both':sum(max(r['earlier_sign'],r['later_sign'])<0 for r in result.values()),
            'tied_both':sum(r['earlier_sign']==r['later_sign']==0 for r in result.values()),
            'positive_with_repeated_negative_family':[name for name,r in result.items() if min(r['earlier_sign'],r['later_sign'])>0 and r['negative_families_in_both']],
            'zero_baseline_only_in_both':[name for name,r in result.items() if not (r['earlier_baseline_only'] or r['later_baseline_only'])]}

def markdown(data):
    names = lambda items: ', '.join(f'`{i}`' for i in items) or 'none'
    lines=['# Replication across two seed ranges','',
           f"The sign of the candidate's accuracy change matched in {data['same_sign']} of {len(data['lanes'])} experiments. Candidates improved aggregate accuracy on both runs in {data['positive_both']} experiments, declined in both in {data['negative_both']}, and tied in both in {data['tied_both']}.",
           '',f"Some aggregate improvements contained a family on which the baseline won in both runs. That occurred in {len(data['positive_with_repeated_negative_family'])} experiments: {names(data['positive_with_repeated_negative_family'])}. The final column shows the lowest family result in the extension. [Every family and paired count](comparison.json)",'',
           '| Experiment | Earlier change, pp | Extension change, pp | Extension change weighting families equally, pp | Lowest extension family, pp |',
           '| --- | ---: | ---: | ---: | --- |']
    for name,r in data['lanes'].items():
        k=r['lowest_later_family']
        lines.append(f"| {name} | {r['earlier_gap_pp']:+.3f} | {r['later_gap_pp']:+.3f} | {r['later_macro_family_gap_pp']:+.3f} | {k} ({r['families'][k]['later_gap_pp']:+.3f}) |")
    lines += ['',f"On {len(data['zero_baseline_only_in_both'])} experiments the candidate never lost a previously correct answer across either run: {names(data['zero_baseline_only_in_both'])}. This describes the tested generators and their registered cases. Real users can supply different language, goals and case frequencies.",'',
              'Percentage-point changes compare candidate and baseline accuracy on identical inputs within each run. Equal-family weighting gives each named family the same weight within its experiment. Overlapping or related templates can make a family appear similar across runs. No independence across trials, real-world traffic weights, or model-level speedup is assumed. [Comparison method](README.md) · [Earlier run](../../results/README.md) · [Extension ledgers](../timed/README.md)','']
    return '\n'.join(lines)

def main():
    here=Path(__file__).resolve().parent
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--earlier',type=Path,default=here/'../../results/summary.json')
    p.add_argument('--later',type=Path,default=here/'../timed/summary.json')
    p.add_argument('--format',choices=('json','markdown'),default='json')
    args=p.parse_args()
    data=compare(json.loads(args.earlier.read_bytes()),json.loads(args.later.read_bytes()))
    if args.format=='json':print(json.dumps(data,sort_keys=True,indent=2))
    else:print(markdown(data),end='')
if __name__=='__main__':main()
