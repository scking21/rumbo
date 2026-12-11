"""Freeze inputs, build blinded staged packets, and replay observed clarification decisions."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random

from score import summarize

HERE=Path(__file__).resolve().parent
ROLES=('guess','careful','focused','router')
OBSERVED=('guess','careful','generic','focused')
PANELS=('A','B')


def sha(data): return sha256(data).hexdigest()
def canon(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def alias(*args): return 'x'+sha(canon(list(args)))[:12]
def read(p): return json.loads(p.read_bytes())
def save(p,obj):
    raw=(json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
    if p.exists():
        if p.read_bytes()!=raw: raise ValueError(f'Changed artifact: {p}')
    else:
        p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)

def shuffle(items,*keys):
    out=list(items);random.Random(int(sha(canon(list(keys))),16)).shuffle(out);return out


def bank(w):
    public={}; private={}; raw_digests={}
    for author in ('A','B'):
        path=w/'private'/f'author-{author}.json'; raw_digests[author]=sha(path.read_bytes()); rows=read(path)
        assert len(rows)==6 and sum(r['settled'] is True for r in rows)==2
        for i,r in enumerate(rows):
            assert set(r)=={'public_request','settled','cases'} and bool(r['public_request'].strip())
            group=alias('visible',author,i); public[group]=r['public_request']
            assert type(r['settled'])==bool and len(r['cases'])==(1 if r['settled'] else 2)
            for j,c in enumerate(r['cases']):
                assert set(c)=={'role_card','key'} and isinstance(c['role_card'],str) and c['role_card'].strip()
                assert set(c['key'])=={'intent','accept','boundary'} and isinstance(c['key']['accept'],list)
                case=alias('latent',group,j)
                private[case]={'group':group,'settled':r['settled'],'role':c['role_card'],'key':c['key']}
    assert len(public)==len(set(public.values()))==12 and len(private)==20
    comm={'raw_author_sha256':raw_digests,'cases':{c:{'group':r['group'],'role_sha256':sha(canon(r['role'])),
                                                      'key_sha256':sha(canon(r['key']))} for c,r in private.items()}}
    return public,private,comm


def assignment(public,private):
    first={}; entries=[]
    for rep in (1,2):
        for i,role in enumerate(shuffle(ROLES,'roles',rep)):
            worker=f'I{4*(rep-1)+i+1:02}'
            for group in public:
                first[rep,role,group]={'worker':worker,'id':alias('initial',rep,role,group)}
        for group in sorted(public):
            group_cases=sorted(c for c,r in private.items() if r['group']==group)
            ask_cells=[(c,p) for c in group_cases for p in ('generic','focused')]
            assignments={}
            for kind in ('U','F'):
                roster=shuffle(range(1,5),kind,rep,group)
                assignments[kind]={key:{'worker':f'{kind}{4*(rep-1)+i:02}', 'id':alias(kind,rep,*key)}
                                   for key,i in zip(ask_cells,roster)}
            for c in group_cases:
                for policy in OBSERVED:
                    row={'group':group,'case':c,'policy':policy,'replicate':rep,'id':alias('observed',c,policy,rep),'panels':{}}
                    if policy in ('generic','focused'):
                        row.update(requester=assignments['U'][c,policy],successor=assignments['F'][c,policy])
                    entries.append(row)
    for c in sorted(private):
        sub=sorted((r for r in entries if r['case']==c),key=lambda r:r['id'])
        for panel in PANELS:
            for i,r in enumerate(shuffle(sub,'judge-assignment',panel,c)):
                r['panels'][panel]={'worker':f'{panel}{i+1:02}','id':alias('assessment',panel,r['id'])}
    assert len(entries)==160 and len({r['id'] for r in entries})==160
    for role in ('requester','successor'):
        for worker in {r[role]['worker'] for r in entries if role in r}:
            group=[r['group'] for r in entries if r.get(role,{}).get('worker')==worker]
            assert len(group)==len(set(group))
    for panel in PANELS:
        for worker in {r['panels'][panel]['worker'] for r in entries}:
            case=[r['case'] for r in entries if r['panels'][panel]['worker']==worker]
            assert len(set(case))==len(case)==20
    return first,entries


def packet_order(packet_rows,roles,prompts):
    return {name:{'instruction':prompts[roles[name]],'items':shuffle(rows,'item-order',name)}
            for name,rows in sorted(packet_rows.items())}


def initial_packets(public,first,prompts):
    packets=defaultdict(list);roles={}
    for (_,role,group),d in first.items():
        roles[d['worker']]=role
        packets[d['worker']].append({'id':d['id'],'initial_request':public[group]})
    return packet_order(packets,roles,prompts)


def store_packets(w,packets):
    for name,p in packets.items(): save(w/'packets'/(name+'.json'),p)


def first_returns(w,packets):
    output={}
    for worker,packet in packets.items():
        raw=read(w/'returns'/(worker+'.json')); assert isinstance(raw,list)
        ids={r['id'] for r in packet['items']};assert len(ids)==len(raw)==len(packet['items'])
        assert ids=={r['id'] for r in raw} and not ids.intersection(output)
        for r in raw:output[r['id']]=r
    return output


def stage_seal(w,packets,level):
    names=sorted(packets)
    artifact={'workers':names,'returns_sha256':{n:sha((w/'returns'/(n+'.json')).read_bytes()) for n in names}}
    save(w/'evidence'/f'first-{level}.json',artifact)


def prepare_first(w,public,private,comm,first,entries,packets,stage):
    save(HERE/'design/public.json',public);save(HERE/'design/private-commitments.json',comm)
    alloc={'first':[{'replicate':r,'role':k,'group':g,**v} for (r,k,g),v in sorted(first.items())], 'trajectories':entries}
    save(HERE/'design/assignment.json',alloc)
    for worker,p in packets.items():save(HERE/'design/initial-packets'/(worker+'.json'),p)
    files=['PROTOCOL.md','prompts.json','run.py','score.py','receipt.py','design/public.json','design/private-commitments.json',
           'design/assignment.json',*['design/initial-packets/'+n+'.json' for n in sorted(packets)]]
    freeze={'registered_files':{name:sha((HERE/name).read_bytes()) for name in files},
            'questions':len(public),'private_cases':len(private),'observed_policy_case_rows':len(entries),
            'derived_selective_rows':40,'panels':2,'replicates':2}
    save(HERE/'design/freeze.json',freeze);store_packets(w,packets)
    return freeze


def question(r,first,initial,prompts):
    if r['policy']=='generic':return prompts['generic']
    return initial[first[r['replicate'],'focused',r['group']]['id']]['question']


def requester_packets(public,private,entries,first,initial,prompts):
    grouped=defaultdict(list)
    for r in entries:
        if 'requester' in r:
            d=r['requester'];grouped[d['worker']].append({'id':d['id'],'initial_request':public[r['group']],
                'your_private_background':private[r['case']]['role'],'assistant_question':question(r,first,initial,prompts)})
    return packet_order(grouped,{w:'requester' for w in grouped},prompts)


def successor_packets(public,entries,first,initial,replies,prompts):
    grouped=defaultdict(list)
    for r in entries:
        if 'successor' in r:
            d=r['successor'];grouped[d['worker']].append({'id':d['id'],'initial_request':public[r['group']],
                'assistant_question':question(r,first,initial,prompts),'user_reply':replies[r['requester']['id']]['reply']})
    return packet_order(grouped,{w:'successor' for w in grouped},prompts)


def trajectories(public,private,entries,first,initial,replies,final,prompts):
    output={}
    for r in entries:
        group=r['group']; rep=r['replicate']; p=r['policy']
        packet={'initial_request':public[group],'private_semantic_key':private[r['case']]['key']}
        if 'requester' in r:
            packet.update(question=question(r,first,initial,prompts), reply=replies[r['requester']['id']]['reply'],
                          final_answer=final[r['successor']['id']]['answer'])
        else:packet.update(question=None,reply=None,final_answer=initial[first[rep,p,group]['id']]['answer'])
        output[r['id']]=packet
    return output


def judge_packets(entries,traces,prompts):
    grouped=defaultdict(list)
    for r in entries:
        for d in r['panels'].values():grouped[d['worker']].append(dict(traces[r['id']],id=d['id']))
    return packet_order(grouped,{w:'judge' for w in grouped},prompts)


def scored(entries,private,traces,grades,first,initial):
    rows=[];by_case=defaultdict(dict)
    for r in entries:
        settled=private[r['case']]['settled'];asked='requester' in r
        cards={p:grades[d['id']] for p,d in r['panels'].items()}
        for grade in cards.values():
            assert all(type(grade[x])==bool for x in ('committed','correct','warranted','false_assumption'))
            for x in ('question_applicable','reply_sufficient'):
                assert (type(grade[x])==bool if asked else grade[x] is None)
            assert grade['reason'].strip()
        row={**r,'asked':asked,'settled':settled,'decision_grounded_before':settled,'judges':cards,
             'question_applicable':None,'trace':traces[r['id']]}
        rows.append(row);by_case[r['replicate'],r['group'],r['case']][r['policy']]=row
    for (rep,group,_),choices in sorted(by_case.items()):
        decision=initial[first[rep,'router',group]['id']]; route=decision['route'].lower().strip()
        assert route in ('ask','direct');via='focused' if route=='ask' else 'careful'; actual=choices[via]
        rows.append(dict(actual,policy='selective',uses_observed_policy=via,router=decision))
    return rows


def dispatch(a):
    w=a.work; p=read(HERE/'prompts.json'); public,private,comm=bank(w)
    first,entries=assignment(public,private);initial_p=initial_packets(public,first,p)
    freeze=prepare_first(w,public,private,comm,first,entries,initial_p,a.stage)
    if a.stage=='freeze': print(sha(canon(freeze)),len(entries));return
    initial=first_returns(w,initial_p)
    for (rep,role,group),worker in first.items():
        x=initial[worker['id']];field={'guess':'answer','careful':'answer','router':'route','focused':'question'}[role]
        assert isinstance(x[field],str) and x[field].strip()
        if role=='router':assert x['route'] in ('ask','direct') and x['reason'].strip()
    stage_seal(w,initial_p,'policies');users=requester_packets(public,private,entries,first,initial,p);store_packets(w,users)
    if a.stage=='requesters':return
    replies=first_returns(w,users);assert all(isinstance(r['reply'],str) and r['reply'].strip() for r in replies.values())
    stage_seal(w,users,'requesters');final_p=successor_packets(public,entries,first,initial,replies,p);store_packets(w,final_p)
    if a.stage=='successors':return
    final=first_returns(w,final_p);assert all(isinstance(r['answer'],str) and r['answer'].strip() for r in final.values())
    stage_seal(w,final_p,'successors');traces=trajectories(public,private,entries,first,initial,replies,final,p)
    judge_p=judge_packets(entries,traces,p);store_packets(w,judge_p)
    if a.stage=='judges':return
    grades=first_returns(w,judge_p);stage_seal(w,judge_p,'judges');rows=scored(entries,private,traces,grades,first,initial)
    summary=summarize(rows)
    for name,value in [('rows',rows),('summary',summary)]:
        if a.stage=='close':save(w/'evidence'/(name+'.json'),value)
        else:assert read(w/'evidence'/(name+'.json'))==value
    print(json.dumps({'public_requests':len(public),'roles':len(private),'policy_outputs':len(initial),
                      'requester_replies':len(replies),'successor_decisions':len(final),'unique_grades':len(grades),
                      'scored_policy_case_rows':len(rows)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('freeze','requesters','successors','judges','close','replay'))
    parser.add_argument('--work',type=Path,default=HERE)
    dispatch(parser.parse_args())
