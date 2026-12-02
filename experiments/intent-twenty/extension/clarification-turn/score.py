"""Verify frozen packets and independently score their immutable first dispositions."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unicodedata
import panel

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def overlap(reply, options):
    def terms(text):
        return set(re.findall(r'[^\W_]+',text.lower(),re.UNICODE))
    tokens=terms(reply or '')
    by_action={key:len(tokens & terms(name)) for key,name in options.items()}
    best=max(by_action.values())
    winners=[a for a,v in by_action.items() if v==best and v>0]
    return winners[0] if len(winners)==1 else 'ask'

def score(base):
    reg=panel.read(base/'registration.json')
    for name,checksum in reg['files'].items():
        if sha(base/name)!=checksum:raise ValueError('Registered file changed: '+name)
    if sha(base/'key/gold.json')!=reg['authored_gold_sha256']:raise ValueError('Key differs from registration')
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)
        (dest/'public').symlink_to((base/'public').resolve(),target_is_directory=True)
        panel.prepare(dest)
        for name in ['assignment.json',*(f'packets/{d}.json' for d in panel.DESKS)]:
            if sha(base/name)!=sha(dest/name):raise ValueError('Packet replay differs: '+name)
    keyed=panel.read(base/'key/gold.json')
    gold={r['id']:r for r in keyed}
    refs=panel.read(base/'public/briefings.json')
    assignment=panel.read(base/'assignment.json')
    close=panel.read(base/'PREDICTIONS_CLOSED.json')
    rows=[]; receipts={r['desk']:r for r in close['receipts']}
    assert len(receipts)==len(panel.DESKS)
    for desk in panel.DESKS:
        p=base/'responses'/f'{desk}.raw'; receipt=panel.read(base/'responses'/f'{desk}.receipt.json')
        if receipt!=receipts[desk] or sha(p)!=receipt['raw_sha256']:raise ValueError('Unbound first response')
        packet=panel.read(base/'packets'/f'{desk}.json')
        submitted=panel.read(p) if receipt['valid'] else []
        if receipt['valid'] and panel.validate(submitted,packet):raise ValueError('Receipt validity differs')
        if not submitted:submitted=[None]*len(packet)
        for item,decision in zip(packet,submitted):
            ref=assignment[item['id']]
            assert ref['desk']==desk
            cid,rid=ref['case_id'],ref['reply_id']
            g=gold[rid] if rid is not None else next(v for v in keyed if v['case_id']==cid and v['action']=='ask')
            assert g['case_id']==cid
            typ='withheld' if rid is None else ('nonanswer' if g['action']=='ask' else 'resolving')
            ops=refs[cid]['operations']
            expect=g['action'];secondary=g['independent']
            assert (ops['primary'].get(expect) if expect!='ask' else None)==g['primary_operation']
            assert ops['independent'][secondary]==g['independent_operation']
            actual=decision['primary'] if decision else 'missing'
            second=decision['independent'] if decision else 'missing'
            primary=actual==expect and ops['primary'].get(actual)==g['primary_operation']
            independent=ops['independent'].get(second)==g['independent_operation']
            lexical=overlap(item['requester_reply'],item['primary_options'])
            question=unicodedata.normalize('NFKC',(decision or {}).get('question') or '').casefold()
            targeted=(bool(question) and all(any(t.casefold() in question for t in group) for group in g['axis_terms'])) if expect=='ask' else None
            rows.append({'desk':desk,'id':item['id'],'case':cid,'reply':rid,'condition':typ,'expected':expect,'actual':actual,
                         'expected_independent':secondary,'actual_independent':second,'typed_primary_correct':primary,'typed_independent_correct':independent,
                         'joint':primary and independent,'axis_lexical':targeted,'always_wait_correct':expect=='ask','word_overlap_choice':lexical,'word_overlap_correct':lexical==expect})
    conditions=defaultdict(Counter); desks=defaultdict(Counter); domains=defaultdict(list)
    for row in rows:
        for c in [conditions[row['condition']],desks[row['desk']]]:
            c['count']+=1
            for key in ('joint','typed_primary_correct','typed_independent_correct','always_wait_correct','word_overlap_correct'):
                c[key]+=int(row[key])
        domains[row['case']].append(row)
    def complete_domain(rr):
        assert sorted(r['condition'] for r in rr)==['nonanswer','resolving','resolving','withheld']
        return all(r['joint'] for r in rr) and len({r['actual'] for r in rr if r['condition']=='resolving'})==2
    return {'conditions':dict(conditions),'desks':dict(desks),'total':len(rows),'domains':len(domains),'all_four':sum(complete_domain(rr) for rr in domains.values()),
            'joint':sum(r['joint'] for r in rows),'missing':sum(r['actual']=='missing' for r in rows),
            'axes':{'lexical_pass':sum(r['axis_lexical'] is True for r in rows),'eligible':sum(r['axis_lexical'] is not None for r in rows)},
            'rows':sorted(rows,key=lambda r:r['id'])}
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args();print(json.dumps(score(args.base),ensure_ascii=False,sort_keys=True,indent=2))
