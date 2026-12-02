"""Display a paired transcript and verify its archived decisions."""
import argparse
import hashlib
import itertools
import json
import sys
import zipfile
import zlib

from run import ROOT, MEASURE_BASE, N
from policies import evaluate, names
from scenarios import FAMILIES, OUT, case

def inspect(seed):
    index = json.loads((ROOT/'packed-index.json').read_text())
    batch_id, offset = divmod(seed-MEASURE_BASE, N)
    if not 0 <= batch_id < index['batches']:
        raise ValueError('seed outside the measured range')
    shard = next(s for s in index['shards'] if s['start'] <= batch_id < s['start']+s['count'])
    with zipfile.ZipFile(ROOT/'shards'/shard['filename']) as arc:
        packed = arc.read(f'{batch_id:05}.z')
    with (ROOT/'batches.jsonl').open() as ledger:
        row = json.loads(next(itertools.islice(ledger, batch_id, batch_id+1)))
    raw = zlib.decompress(packed)
    if hashlib.sha256(raw).hexdigest() != row['raw_sha256']:
        raise RuntimeError('archived raw batch differs from its ledger hash')
    width = 1+len(names)
    recorded = tuple(OUT[i] for i in raw[width*offset:width*(offset+1)])
    family = FAMILIES[offset % len(FAMILIES)]
    scope, turns, gold = case(seed, family)
    if recorded != (gold, *evaluate(scope, turns)):
        raise RuntimeError('regenerated decisions differ from archived results')
    return dict(seed=seed,batch=batch_id,offset=offset,family=family,target=scope,turns=turns,
                gold=recorded[0],archived_predictions=dict(zip(names, recorded[1:])))

if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('seed', type=int)
    print(json.dumps(inspect(args.parse_args().seed), ensure_ascii=False, indent=2))
