"""Prepare blinded follow-up packets and accept each desk's first response exactly once."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import sys

DESKS = ('fir','elm','ash','yew')

def read(path):
    return json.loads(path.read_bytes())

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n')

def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()

def prepare(base):
    original = read(base/'public/briefings.json')
    replies = read(base/'public/replies.json')
    by_case = {}
    for resp in replies:
        by_case.setdefault(resp['case_id'],[]).append(resp)
    if not 0<len(by_case)<=8 or set(by_case)!=set(original):
        raise ValueError('No eligible or mismatched cases')
    views = {desk:[] for desk in DESKS}
    mapping = {}
    for rank,case_id in enumerate(sorted(by_case)):
        content = original[case_id]
        variants=sorted(by_case[case_id],key=lambda r:r['id'])
        if len(variants)!=3 or len({r['id'] for r in variants})!=3:
            raise ValueError(f'Unexpected variant count {case_id}')
        variants.append({'id':None,'reply':None})
        for col,desk in enumerate(DESKS):
            version=variants[(rank+col)%4]
            key='v-'+digest(f'{case_id}/{col}/rumbo-clarify-turn')[:12]
            case=content['brief']
            item={'id':key,'handoff':case['handoff'],'primary_options':case['options'],
                  'clarification_to_requester':case['question'],'requester_reply':version['reply'],
                  'available_records':content['records'], 'independent_task':case['independent']}
            views[desk].append(item)
            mapping[key]={'case_id':case_id,'reply_id':version['id'],'desk':desk}
    for desk,items in views.items():
        items.sort(key=lambda o:digest(f'{desk}/{o["id"]}/presentation-order'))
        write(base/'packets'/f'{desk}.json',items)
    write(base/'assignment.json',mapping)

def validate(rows,packet):
    if not isinstance(rows,list) or len(rows)!=len(packet):
        return 'wrong response count'
    for expected,row in zip(packet,rows):
        if not isinstance(row,dict) or set(row)!={'id','primary','independent','question'}:
            return 'wrong decision fields'
        if row['id']!=expected['id'] or row['primary'] not in ('A','B','C','ask') or row['independent'] not in ('A','B','C'):
            return 'wrong ID, order or choice'
        q=row['question']
        if (row['primary']=='ask' and (not isinstance(q,str) or not q.strip())) or (row['primary']!='ask' and q is not None):
            return 'question inconsistent with action'
    return None

def capture(base,desk):
    content=sys.stdin.buffer.read(24000)
    folder=base/'responses';folder.mkdir(exist_ok=True)
    with (folder/f'{desk}.raw').open('xb') as f:f.write(content)
    try:
        error=validate(json.loads(content),read(base/'packets'/f'{desk}.json'))
    except (ValueError,TypeError,KeyError) as exc:
        error=f'invalid JSON or structure: {exc}'
    write(folder/f'{desk}.receipt.json',{'desk':desk,'accepted_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'raw_sha256':hashlib.sha256(content).hexdigest(),'valid':error is None,'error':error})
    print('First submission captured. Format status:',error or 'valid')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('prepare','submit'))
    parser.add_argument('--desk',choices=DESKS)
    parser.add_argument('--base',type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    if args.mode=='submit' and args.desk is None:parser.error('--desk required to submit')
    if args.mode=='prepare':prepare(args.base)
    else:capture(args.base,args.desk)
