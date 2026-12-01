#!/usr/bin/env python3
"""Post hoc, label-swapped within-topic and evidence-stratified descriptive summaries."""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

def main():
    rows=list(csv.DictReader(Path(sys.argv[1]).open()))
    cases=defaultdict(list)
    for row in rows:
        cases[row['topic_id'],row['condition']].append(row)
    result={}
    for pred in ('forced','lexical'):
        for cond in ('R','W'):
            actual=swapped=changed=both=0
            for (t,a),pair in cases.items():
                if a!=cond:
                    continue
                left,right=pair
                assert left['gold']!=right['gold']
                actual+=int(left[pred]==left['gold'])+int(right[pred]==right['gold'])
                swapped+=int(left[pred]==right['gold'])+int(right[pred]==left['gold'])
                changed+=left[pred]!=right[pred]
                both+=left[pred]==left['gold'] and right[pred]==right['gold']
            result[f'{pred}_{cond}']={'n_targets':32,'topics':16,'actual_correct':actual,'other_target_correct':swapped,'different_guesses_across_targets':changed,'both_targets_correct':both}
    sub=defaultdict(Counter)
    for row in rows:
        if row['condition']!='R':
            continue
        group='exact_collision' if row['collision']=='1' else 'other_indeterminate' if row['warrant_expected']=='?' else 'analyst_unique'
        z=sub[group]
        z['n']+=1
        z['native_correct']+=int(row['forced_hit'])
        z['lexical_correct']+=int(row['lexical_hit'])
        z['abstained']+=int(row['abstained'])
    result['retained_evidence_groups']=dict(sub)
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')

if __name__=='__main__':
    main()
