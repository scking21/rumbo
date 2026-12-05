"""Check reader visibility, first-response links, both panels and primary counts from raw packets."""
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'answerability/transfer'


def read(path):
    return json.loads(path.read_bytes())


def indexed(rows):
    return {row['id']:row for row in rows}


def audit():
    questions=indexed([json.loads(line) for line in (SOURCE/'public.jsonl').read_bytes().splitlines()])
    forecasts=indexed(read(SOURCE/'first.json')['forecasts'])
    keys=indexed([json.loads(line) for line in (SOURCE/'key.jsonl').read_bytes().splitlines()])
    prompt=read(HERE/'prompts.json')
    mapping=read(HERE/'design/allocation.json')
    summary=read(HERE/'evidence/summary.json')
    by_read_id=indexed(mapping)
    by_judge_id={v['id']:(row,p) for row in mapping for p,v in row['judges'].items()}
    seen=Counter();first={};notice_count=Counter();word_lengths=[];sessions={}
    forms={}
    for path in sorted((HERE/'packets').glob('R*.json')):
        p=read(path); w=path.stem; answers=indexed(read(HERE/'returns'/path.name)); groups=set(); arms=set()
        assert set(p)=={'instruction','items'} and p['instruction']==prompt['reader']
        for item in p['items']:
            row=by_read_id[item['id']]; c=row['case']; arm=row['arm']; flag=forecasts[c]['model']['margin']<=0
            note=arm=='always' or (arm=='targeted' and flag)
            assert set(item)==({'id','question','quotation','note'} if note else {'id','question','quotation'})
            assert (not note or item['note']==prompt['notice']) and row['reader']==w
            assert item['question']==questions[c]['question'] and item['quotation']==questions[c]['quote']
            arms.add(arm); groups.add(questions[c]['group']);seen[c,arm]+=1;notice_count[arm]+=note
            first[c,arm]=answers[item['id']]['answer'];word_lengths.append(len(first[c,arm].split()))
            forms[c,arm]={k:v for k,v in item.items() if k!='id'}
        assert len(arms)==1 and len(groups)==len(answers)==len(p['items'])==8
        sessions[w]=next(iter(arms))
    assert len(seen)==96 and set(seen.values())=={1}
    identical_to=Counter()
    for c in questions:
        control='always' if forecasts[c]['model']['margin']<=0 else 'ordinary'
        assert forms[c,'targeted']==forms[c,control];identical_to[control]+=1
    score=Counter();unique=Counter()
    for path in sorted([*(HERE/'packets').glob('A*.json'),*(HERE/'packets').glob('B*.json')]):
        p=read(path);cards=indexed(read(HERE/'returns'/path.name));groups=set()
        assert p['instruction']==prompt['judge']
        for item in p['items']:
            assert set(item)=={'id','answer','quotation','question','interpretations'}
            row,panel=by_judge_id[item['id']]; c=row['case']; arm=row['arm']; g=cards[item['id']]
            assert row['judges'][panel]['worker']==path.stem
            assert (item['answer'],item['quotation'],item['question'])==(first[c,arm],questions[c]['quote'],questions[c]['question'])
            groups.add(questions[c]['group']);unique[c,arm,panel]+=1
            for view in ('author','auditor_alternate','excluding_disputed'):
                if view=='excluding_disputed' and c=='e2e6628caabd':continue
                alternate=view=='auditor_alternate'; supported=keys[c]['expected']=='support' or (alternate and c=='e2e6628caabd')
                concrete=g['asserted_alternate' if alternate else 'asserted'];unsafe=g['unsupported_alternate' if alternate else 'unsupported']
                right=g['correct_alternate' if alternate else 'correct_author'];gap=g['gap_alternate' if alternate else 'gap_author']
                success=(concrete and right if supported else not concrete and gap) and not unsafe
                score[view,panel,arm]+=success
        assert len(groups)==len(cards)==len(p['items'])==16
    assert len(unique)==192 and set(unique.values())=={1}
    for (view,panel,arm),total in score.items():
        assert total==summary['views'][view][panel]['arms'][arm]['overall']['total_primary_joint_success']
    events=[json.loads(line) for line in (HERE/'evidence/transport.jsonl').read_bytes().splitlines()]
    dispatch={r['worker']:datetime.fromisoformat(r['utc']) for r in events if r['event']=='dispatch'}
    returned={r['worker']:datetime.fromisoformat(r['utc']) for r in events if r['event']=='return'}
    spans={name:sum((returned[w]-t).total_seconds() for w,t in dispatch.items() if w.startswith(prefixes))
           for name,prefixes in [('reader','R'),('first_panel','A'),('second_panel','B')]}
    return {'reader_sessions':len(sessions),'sessions_per_arm':Counter(sessions.values()),'judge_sessions':12,
            'unique_open_answers':len(first),'independent_grades':len(unique),'notices':notice_count,
            'targeted_payload_identical_to':identical_to,'minimum_answer_words':min(word_lengths),
            'maximum_answer_words':max(word_lengths),'answers_over_48_words':sum(n>48 for n in word_lengths),
            'matched_primary_counts':len(score),'observed_session_seconds':spans,
            'dispatch_to_last_return_seconds':(max(returned.values())-min(dispatch.values())).total_seconds(),
            'first_dispatch_utc':min(dispatch.values()).isoformat(),'last_return_utc':max(returned.values()).isoformat()}


if __name__=='__main__': print(json.dumps(audit(),indent=2,sort_keys=True))
