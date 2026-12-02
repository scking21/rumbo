"""Select actual Taskmaster-1 human question/reply events with reproducible lexical strata."""
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import urllib.request

HERE=Path(__file__).resolve().parent
PIN='d92cb6af3005f1dc09c39e75e7daf4a04905e00b'
SOURCE_SHA='cd3bc4e968487315d412c044d30af2bf0a4b33c3ef8b74c589f1e1fa832bf72f'
URL=f'https://raw.githubusercontent.com/google-research-datasets/Taskmaster/{PIN}/TM-1-2019/woz-dialogs.json'
STRATA=('external_or_defer','uncertainty','correction','repeat_confirmation','new_value')
REQUESTED={'external_or_defer':10,'uncertainty':10,'correction':10,'repeat_confirmation':10,'new_value':8}
PATTERNS={
 'external_or_defer':r"\b(?:call (?:you )?back|get back to you|(?:need to|have to|must|let me) (?:first )?(?:check|ask|confirm|find out|talk)|think about (?:it|that)|not ready to (?:order|book|decide)|can(?:not|'t) (?:decide|confirm) (?:yet|until)|(?:do not|don't) have (?:that|the) information)\b",
 'uncertainty':r"\b(?:i (?:do not|don't|dont) know|i(?:'m| am) not sure|not sure (?:yet|what|if|which|when)|haven't decided|have not decided|not decided)\b",
 'correction':r"\b(?:i (?:said|meant|asked for|wanted)|not (?:what i|the one)|actually[, ]|instead of|no[, ]+(?:i|it|that|we|my|not))\b"}
POSITIVE=re.compile(r"^(?:yes|yeah|yep|correct|that(?:'s| is) (?:right|correct)|exactly|right)\b",re.I)
CONTACT=re.compile(r"@|\b(?:credit card|debit card|my name is|your last name|last name is|my email|e-mail|phone number|my address|social security|date of birth)\b|(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)|\b\d{1,5}\s+(?:[A-Za-z]+\s+){1,3}(?:street|st\.|avenue|ave\.|road|rd\.|drive|boulevard|blvd\.)\b",re.I)


def sha(x):return sha256(x).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def normal(s):return ' '.join(re.findall(r"[\w']+",s.casefold().replace('’',"'")))

def load(path):
    if not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        req=urllib.request.Request(URL,headers={'User-Agent':'rumbo-clarification-transfer'})
        data=urllib.request.urlopen(req,timeout=80).read();assert sha(data)==SOURCE_SHA;path.write_bytes(data)
    data=path.read_bytes();assert sha(data)==SOURCE_SHA;return json.loads(data)


def turns(dialogue):
    result=[]
    for u in dialogue['utterances']:
        if not result or u['speaker']!=result[-1]['speaker']:
            result.append({'speaker':u['speaker'],'pieces':[],'indices':[],'entities':[]})
        t=result[-1];t['pieces'].append(u['text']);t['indices'].append(u['index'])
        for segment in u.get('segments',[]):
            val=normal(segment['text'])
            if val and not CONTACT.search(val):t['entities'].append(val)
    for t in result:t['text']=' '.join(t['pieces'])
    return result


def types(history,q,u):
    answer=u['text'].replace('’',"'");labels=[]
    for bucket,pattern in PATTERNS.items():
        if re.search(pattern,answer,re.I):labels.append(bucket)
    user_values={v for t in history if t['speaker']=='USER' for v in t['entities'] if len(v)>=2}
    question=' '+normal(q['text'])+' '
    previously_heard=any((' '+v+' ') in question for v in user_values)
    if previously_heard and POSITIVE.search(answer.strip()) and len(answer.split())<=8:labels.append('repeat_confirmation')
    if any(v not in user_values for v in u['entities']) and len(answer.split())<=32 and not POSITIVE.search(answer.strip()):labels.append('new_value')
    return labels


def display(t):return {'speaker':t['speaker'],'text':t['text'],'indices':t['indices']}

def sample(dialogues):
    eligible=defaultdict(list);metrics=Counter()
    for d in dialogues:
        ts=turns(d)
        for i in range(1,len(ts)-1):
            hist=ts[:i];q=ts[i];u=ts[i+1]
            if q['speaker']!='ASSISTANT' or u['speaker']!='USER' or '?' not in q['text'] or not any(t['speaker']=='USER' for t in hist):continue
            metrics['preceding_user_and_question_reply']+=1
            if len(hist)>28 or sum(len(t['text']) for t in hist)>4500 or len(q['text'])>380 or len(u['text'])>420:continue
            text=' '.join(t['text'] for t in (*hist,q,u))
            if CONTACT.search(text):continue
            metrics['within_length_and_contact_screen']+=1
            labels=types(hist,q,u)
            if not labels:continue
            key='h'+sha(canon([d['conversation_id'],q['indices'],u['indices']]))[:13]
            item={'id':key,'source_kind':'human','dialogue_id':d['conversation_id'],'instruction_id':d['instruction_id'],
                  'history':[display(t) for t in hist],'question':display(q),'reply':display(u),'eligible_buckets':labels}
            for bucket in labels:eligible[bucket].append(item)
    used=set();rows=[]
    for b in STRATA:
        chosen=0
        for row in sorted(eligible[b],key=lambda r:sha(canon(['clarification-human-v1',b,r['id']]))):
            if row['dialogue_id'] in used:continue
            used.add(row['dialogue_id']);rows.append(dict(row,stratum=b));chosen+=1
            if chosen==REQUESTED[b]:break
    assert len(used)==len(rows)
    return sorted(rows,key=lambda r:r['id']),{'source_commit':PIN,'source_sha256':SOURCE_SHA,'source_dialogues':len(dialogues),
        'selection_seed':'clarification-human-v1','filters':metrics,'eligible_events':{b:len(eligible[b]) for b in STRATA},
        'requested':REQUESTED,'selected':Counter(r['stratum'] for r in rows)}


def write(path,data):
    raw=(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode();path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():assert path.read_bytes()==raw,path
    else:path.write_bytes(raw)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    rows,receipt=sample(load(a.source));write(a.out/'human-events.json',rows);write(a.out/'sample.json',receipt);print(json.dumps(receipt,sort_keys=True))
