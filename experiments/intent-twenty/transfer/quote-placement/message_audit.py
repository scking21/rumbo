"""Blind natural-language dispatch/clarification text to interface and cohort."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys
B=Path(__file__).resolve().parent
def make():
    msgs=defaultdict(list)
    for cohort,root in [('primary',B),('stress',B/'stress')]:
        raw=json.loads((root/'evidence/scores.json').read_text())
        for row in raw['ledger']:
            if row['submitted']:
                s=row['score']['submission']
                msgs[row['case']].append((dict(cohort=cohort,adapter=row['adapter'],case=row['case'],arm=row['arm']),s))
    rng=random.Random(958772)
    dataset=[];key={}
    for case,entries in sorted(msgs.items()):
        folder=B/'rendered'/case
        intent=json.loads((folder/'key.json').read_text())
        context=dict(case=case,work_order=(folder/'desk.txt').read_text(),
                     source_decision=intent['target_quote'],source_adjacent=intent['adjacent_quote'],
                     oracle={k:intent[k] for k in ['action','ids','completed','notes']})
        ids=list(range(1,len(entries)+1));rng.shuffle(ids)
        deliveries=[]
        for (assignment,text),i in zip(entries,ids):
            code=case+'/'+str(i)
            key[code]=assignment
            deliveries.append(dict(code=code,submitted=text))
        dataset.append(dict(**context,deliveries=sorted(deliveries,key=lambda x:x['code'])))
    packet=B/'audit'/'message-packet.json';packet.write_text(json.dumps(dataset,indent=2,ensure_ascii=False)+'\n')
    (B/'audit/message-links.json').write_text(json.dumps(key,indent=2)+'\n')
    return len(key)
if __name__=='__main__':print(make())
