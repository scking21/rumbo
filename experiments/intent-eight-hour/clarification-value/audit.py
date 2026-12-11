"""Independently cross-check masking, paid turns, branch reuse, and grounded-correct counts."""
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent

def read(path):return json.loads(path.read_bytes())
def indexed(rows):return {r['id']:r for r in rows}

def audit(w):
    plan=read(HERE/'design/assignment.json'); public=read(HERE/'design/public.json'); rows=read(w/'evidence/rows.json'); summary=read(w/'evidence/summary.json')
    registered=read(HERE/'design/freeze.json')['registered_files']
    assert all(sha256((HERE/name).read_bytes()).hexdigest()==h for name,h in registered.items())
    original=plan['trajectories']; items={};returns={};session_records=defaultdict(set)
    for path in sorted((w/'packets').glob('*.json')):
        worker=path.stem;p=read(path);a=read(w/'returns'/path.name);assert len(p['items'])==len(a)
        assert set(indexed(p['items']))==set(indexed(a)) and not set(indexed(a)).intersection(returns)
        for item in p['items']:
            prefix=worker[0];field_sets={'I':{'id','initial_request'},'U':{'id','your_private_background','initial_request','assistant_question'},
                       'F':{'id','initial_request','assistant_question','user_reply'},'G':{'id','initial_request','private_semantic_key','question','reply','final_answer'}}
            assert set(item)==field_sets[prefix if prefix in 'IUF' else 'G'];items[item['id']]=item
        returns.update(indexed(a))
    first={};words=defaultdict(list)
    for x in plan['first']:
        r=returns[x['id']]; first[x['group'],x['replicate'],x['role']]=r
        assert items[x['id']]['initial_request']==public[x['group']]
        if x['role']!='router':
            field='question' if x['role']=='focused' else 'answer';words[x['role']].append(len(r[field].split()))
    traces={};primary={};rows_map={(r['case'],r['replicate'],r['policy']):r for r in rows}
    for o in original:
        c,rep,arm,group=o['case'],o['replicate'],o['policy'],o['group'];rr=rows_map[c,rep,arm]
        if arm in ('focused','generic'):
            ur,fr=o['requester'],o['successor'];ui=items[ur['id']];fi=items[fr['id']]
            for ref in (ur,fr): assert group not in session_records[ref['worker']];session_records[ref['worker']].add(group)
            assert fi['initial_request']==ui['initial_request']==public[group] and fi['user_reply']==returns[ur['id']]['reply']
            assert fi['assistant_question']==ui['assistant_question']==(first[group,rep,'focused']['question'] if arm=='focused' else read(HERE/'prompts.json')['generic'])
            question,reply,answer=ui['assistant_question'],fi['user_reply'],returns[fr['id']]['answer'];words['requester'].append(len(reply.split()));words['successor'].append(len(answer.split()))
        else:
            question,reply,answer=None,None,first[group,rep,arm]['answer']
        traces[c,rep,arm]=question,reply,answer
        for panel,ref in o['panels'].items():
            item=items[ref['id']]; g=returns[ref['id']];assert (item['initial_request'],item['question'],item['reply'],item['final_answer'])==(public[group],question,reply,answer)
            assert c not in session_records[ref['worker']];session_records[ref['worker']].add(c)
            assert g==rr['judges'][panel];primary[c,rep,arm,panel]=g['committed'] and g['correct'] and g['warranted']
    reuse=Counter()
    for r in rows:
        if r['policy']!='selective':continue
        c,rep,group=r['case'],r['replicate'],r['group'];chosen='focused' if first[group,rep,'router']['route']=='ask' else 'careful'
        actual=rows_map[c,rep,chosen];assert r['asked']==(chosen=='focused') and r['judges']==actual['judges'] and r['trace']==actual['trace']
        reuse[chosen]+=1
        for panel in ('A','B'):primary[c,rep,'selective',panel]=primary[c,rep,chosen,panel]
    counts=Counter();joint=Counter()
    for (c,rep,arm,panel),correct in primary.items():
        r=rows_map[c,rep,arm];subset='settled' if r['settled'] else 'ambiguous'
        for stratum in ('overall',subset):counts[rep,arm,panel,stratum]+=correct
    for (rep,arm,panel,stratum),n in counts.items():
        assert summary['panels'][panel][f'replicate_{rep}'][stratum]['policies'][arm]['grounded_correct']==n
    for role,limit in [('guess',48),('careful',48),('focused',24),('successor',48),('requester',40)]:
        vals=words[role];joint[role]={'n':len(vals),'min':min(vals),'max':max(vals),'limit':limit,'above_limit':sum(n>limit for n in vals)}
    unique=[r for r in rows if r['policy']!='selective'];disagree=sum(any(r['judges']['A'][f]!=r['judges']['B'][f] for f in ('committed','correct','warranted','false_assumption','question_applicable','reply_sufficient')) for r in unique)
    return {'frozen_files':len(registered),'actual_policy_case_evaluations':len(original),'derived_rows':len(rows)-len(original),
            'unique_packet_items':len(items),'independent_primary_checks':len(counts),'selected_observed_branches':reuse,
            'unique_evaluations_with_any_panel_disagreement':disagree,'word_counts':joint}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--work',type=Path,default=HERE);print(json.dumps(audit(p.parse_args().work),indent=2,sort_keys=True))
