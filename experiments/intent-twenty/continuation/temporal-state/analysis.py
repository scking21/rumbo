"""Aggregate raw case outcomes. Does not call the candidate or consult the scenarios."""
import collections, itertools, json, struct, zlib
from run import ROOT,N
from policies import names
from scenarios import FAMILIES, OUT
W=1+len(names)
def summarize():
    counts=collections.Counter()
    for p in sorted((ROOT/'raw').glob('*.z')):
        raw=zlib.decompress(p.read_bytes())
        families=itertools.cycle(FAMILIES)
        counts.update(zip(families,struct.iter_unpack(str(W)+'B',raw)))
    metrics=collections.defaultdict(collections.Counter)
    paired=collections.defaultdict(collections.Counter)
    for (family,x),n in counts.items():
        gold=OUT[x[0]]
        for idx,name in enumerate(names):
            p=OUT[x[1+idx]]
            metric='correct' if p==gold else ('harmful_action' if p not in ('KEEP','ASK') else
                'overclarification' if p=='ASK' else 'missed_clarification' if gold=='ASK' else 'missed_edit')
            metrics[family,name][metric]+=n
            metrics['ALL',name][metric]+=n
            if name=='candidate': continue
            a=x[1+names.index('candidate')]==x[0]
            b=x[1+idx]==x[0]
            pair='both' if a and b else 'candidate_only' if a else 'other_only' if b else 'neither'
            paired[family,name][pair]+=n
            paired['ALL',name][pair]+=n
    def nested(col):
        return {f:{p:dict(v) for (fam,p),v in col.items() if fam==f} for f in (*FAMILIES,'ALL')}
    results=dict(metrics=nested(metrics),paired=nested(paired))
    (ROOT/'results.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    return results
if __name__=='__main__':summarize()
