"""Freeze masked human-clarification packets, capture first responses, and replay grades."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random

from sample import write,canon,sha
from score import summarize,VIEWS,STATES,FUNCTIONS,GRADES

HERE=Path(__file__).resolve().parent
PANELS=('A','B')

def read(path):return json.loads(path.read_bytes())
def opaque(*parts):return 'v'+sha(canon(parts))[:12]
def shuffled(xs,*seed):
    data=list(xs);random.Random(int(sha(canon(seed)),16)).shuffle(data);return data

def materials():
    rows=read(HERE/'design/human-events.json');controls=read(HERE/'design/control-author.json');assert len(controls)==4
    for n,c in enumerate(controls):
        assert set(c)=={'history','question','reply'} and len(c['history'])>=2 and c['question'].strip() and c['reply'].strip()
        assert all(t['speaker'] in ('USER','ASSISTANT') and t['text'].strip() for t in c['history'])
        key=opaque('independent-control',n)
        rows.append({'id':key,'source_kind':'boundary_control','dialogue_id':key,'stratum':'authored_boundary',
                     'history':c['history'],'question':{'speaker':'ASSISTANT','text':c['question']},'reply':{'speaker':'USER','text':c['reply']}})
    return {r['id']:r for r in rows}

def source(e):return [{k:t[k] for k in ('speaker','text')} for t in (*e['history'],e['question'],e['reply'])]

def indices(e,view):
    n=len(e['history']);i=list(range(n))
    if view in ('question','exchange'):i.append(n)
    if view in ('reply','exchange'):i.append(n+1)
    return i

def assignment(es):
    defs={k:{'sources':{},'views':{}} for k in sorted(es)}
    for prefix in ('T','K','L'):
        for i,c in enumerate(shuffled(sorted(es),'sources',prefix)):
            defs[c]['sources'][prefix]={'worker':f'{prefix}{1+i%4:02}','id':opaque('source',prefix,c)}
    for role in ('R','A','B'):
        for i,c in enumerate(shuffled(sorted(es),'views',role)):
            roster=list(range(1+(i%3)*4,5+(i%3)*4))
            for v,num in zip(shuffled(VIEWS,'per-source',role,c),roster):
                defs[c]['views'].setdefault(v,{})[role]={'worker':f'{role}{num:02}','id':opaque('view',role,c,v)}
    return defs

def packed(grouped,prompt):return {w:{'instruction':prompt,'items':shuffled(it,'order',w)} for w,it in sorted(grouped.items())}

def topics(es,plan,prompts):
    groups=defaultdict(list)
    for c,e in es.items():
        d=plan[c]['sources']['T'];groups[d['worker']].append({'id':d['id'],'operator_question':e['question']['text']})
    return packed(groups,prompts['topic'])

def ref_packets(es,plan,topic,prompts):
    groups=defaultdict(list)
    for c,e in es.items():
        for prefix in ('K','L'):
            d=plan[c]['sources'][prefix];groups[d['worker']].append({'id':d['id'],'topic':topic[c],'actual_source':source(e)})
    return packed(groups,prompts['reference'])

def reader_packets(es,plan,topic,prompts):
    groups=defaultdict(list)
    for c,e in es.items():
        full=source(e)
        for v in VIEWS:
            d=plan[c]['views'][v]['R'];groups[d['worker']].append({'id':d['id'],'topic':topic[c],'displayed_turns':[full[i] for i in indices(e,v)]})
    return packed(groups,prompts['reader'])

def judges(es,plan,topic,refs,answers,prompts):
    groups=defaultdict(list)
    for c,e in es.items():
        for v in VIEWS:
            for panel in PANELS:
                d=plan[c]['views'][v][panel];ref=refs[c,panel]
                groups[d['worker']].append({'id':d['id'],'topic':topic[c],'actual_source':source(e),'displayed_zero_based_turn_indices':indices(e,v),
                    'first_answer':answers[c,v],'source_reference':{k:value for k,value in ref.items() if k!='id'}})
    return packed(groups,prompts['judge'])

def store(w,packets):
    for worker,p in packets.items():write(w/'packets'/(worker+'.json'),p)

def capture(w,ps,stage):
    all_rows={};hashes={}
    for worker,p in ps.items():
        path=w/'returns'/(worker+'.json');rr=read(path);hashes[worker]=sha(path.read_bytes());ids={i['id'] for i in p['items']}
        assert isinstance(rr,list) and len(rr)==len(ids)==len(p['items']) and {r['id'] for r in rr}==ids and not ids.intersection(all_rows)
        all_rows.update({r['id']:r for r in rr})
    write(w/'evidence'/('first-'+stage+'.json'),{'returns_sha256':hashes,'first_items':len(all_rows)})
    return all_rows

def freeze(es,plan,top):
    write(HERE/'design/assignment.json',plan)
    for worker,p in top.items():write(HERE/'design/topic-packets'/(worker+'.json'),p)
    names=['PROTOCOL.md','prompts.json','SOURCE.md','sample.py','score.py','run.py','receipt.py','design/human-events.json','design/sample.json','design/control-author.json','design/assignment.json',*['design/topic-packets/'+w+'.json' for w in sorted(top)]]
    write(HERE/'design/freeze.json',{'registered_files':{n:sha((HERE/n).read_bytes()) for n in names},'source_events':len(es),'human_events':sum(e['source_kind']=='human' for e in es.values()),'views':list(VIEWS),'panels':list(PANELS)})

def execute(a):
    w=a.work;es=materials();p=read(HERE/'prompts.json');plan=assignment(es);ts=topics(es,plan,p)
    freeze(es,plan,ts);store(w,ts)
    if a.stage=='freeze':return
    t=capture(w,ts,'topics');topic={c:t[s['sources']['T']['id']]['topic'] for c,s in plan.items()};assert all(z.strip() for z in topic.values())
    reference_ps=ref_packets(es,plan,topic,p);store(w,reference_ps)
    if a.stage=='references':return
    captures=capture(w,reference_ps,'references');refs={}
    for c,s in plan.items():
        for panel,prefix in zip(PANELS,('K','L')):
            ref=captures[s['sources'][prefix]['id']];assert ref['state'] in STATES and ref['reply_function'] in FUNCTIONS
            assert all(type(ref[k])==bool for k in ('settled_before','question_applicable','external_block'))
            assert all(isinstance(ref[k],str) and ref[k].strip() for k in ('known','open','unacceptable','rationale'))
            refs[c,panel]=ref
    readers=reader_packets(es,plan,topic,p);store(w,readers)
    if a.stage=='readers':return
    ans=capture(w,readers,'readers');answers={(c,v):ans[s['views'][v]['R']['id']]['answer'] for c,s in plan.items() for v in VIEWS};assert all(z.strip() for z in answers.values())
    jp=judges(es,plan,topic,refs,answers,p);store(w,jp)
    if a.stage=='judges':return
    graded=capture(w,jp,'judges');rows=[]
    for c,e in es.items():
        for v in VIEWS:
            panels={}
            for panel in PANELS:
                g=graded[plan[c]['views'][v][panel]['id']];assert all(type(g[k])==bool for k in GRADES) and g['rationale'].strip()
                panels[panel]={'reference':refs[c,panel],'grade':g}
            rows.append({'case':c,'view':v,'dialogue_id':e['dialogue_id'],'source_kind':e['source_kind'],'stratum':e['stratum'],'topic':topic[c],'answer':answers[c,v],'panels':panels})
    for n,o in [('rows',rows),('summary',summarize(rows))]:
        path=w/'evidence'/(n+'.json')
        if a.stage=='close':write(path,o)
        else:assert read(path)==o
    print(json.dumps({'events':len(es),'first_topics':len(t),'independent_references':len(captures),'first_answers':len(answers),'independent_grades':len(graded)}))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('stage',choices=('freeze','references','readers','judges','close','replay'));ap.add_argument('--work',type=Path,default=HERE);execute(ap.parse_args())
