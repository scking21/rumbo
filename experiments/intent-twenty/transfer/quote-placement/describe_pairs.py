"""Descriptive case accounting for row retention, actual jobs and lookup cost within paired outcome groups."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
def describe(root):
    root=Path(root)
    data=json.loads((root/'evidence/scores.json').read_text())
    by_key={(r['case'],r['adapter'],r['arm']):r for r in data['ledger']}
    result={}
    for adapter in ['Claude','Codex']:
        groups=defaultdict(Counter)
        cases=[]
        for pair in [p for p in data['pairs'] if p['adapter']==adapter]:
            case=pair['case']
            b,c=[by_key[case,adapter,arm] for arm in ['baseline','candidate']]
            before,after=b['contents'],c['contents']
            s=pair['score_comparison']['joint_exact']
            bucket=groups[s];bucket['pairs']+=1
            for arm,r in [('baseline',b),('candidate',c)]:
                for k in ['lookup_all_calls','lookup_all_bytes','lookup_accepted_calls','open_all_bytes']:
                    bucket[arm+'_'+k]+=r['costs'][k]
            expected=set(c['key']['completed'])
            posted={r['arm']:set(r['score']['submission']['completed']) if r['submitted'] and r['score']['valid_fields'] else set() for r in [b,c]}
            correct={k:v & expected for k,v in posted.items()}
            baseline=(root/'rendered'/case/adapter/'baseline.txt').read_text()
            cases.append(dict(case=case,
                native_marker='truncated' if '…(truncated)' in baseline else 'omitted' if '…(omitted)' in baseline else 'none',
                chosen_source=after['quotes'] if not pair['content_change']['same_view'] else None,
                changed=not pair['content_change']['same_view'],
                physical={f:[before[f],after[f]] for f in ['target_row','target_quote','adjacent_row','adjacent_quote','row_count','view_chars']},
                target_quote_gained=not before['target_quote'] and after['target_quote'],
                adjacent_row_lost=before['adjacent_row'] and not after['adjacent_row'],
                adjacent_row_gained=not before['adjacent_row'] and after['adjacent_row'],
                correct_independent_postings_lost=sorted(correct['baseline']-correct['candidate']),
                correct_independent_postings_gained=sorted(correct['candidate']-correct['baseline']),
                extraneous_postings={k:sorted(v-expected) for k,v in posted.items()},
                relative_score=pair['score_comparison'],calls=[b['costs']['lookup_all_calls'],c['costs']['lookup_all_calls']],
                bytes=[b['costs']['lookup_all_bytes'],c['costs']['lookup_all_bytes']]))
        result[adapter]=dict(joint_outcome_cost_groups=dict(groups),cases=cases)
    return result
if __name__=='__main__':
    dest=Path(sys.argv[1]);dest.write_text(json.dumps({key:describe(root) for key,root in [('primary',Path(__file__).parent),('stress',Path(__file__).parent/'stress')]},ensure_ascii=False,indent=2)+'\n')
