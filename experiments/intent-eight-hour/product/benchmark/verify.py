#!/usr/bin/env python3
"""Reconstruct saved lookup packets from source/package stdout without importing the replay or reader."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path


def content(folder, name):
    path = folder/name
    if path.exists():
        return path.read_bytes()
    return gzip.decompress((folder/(name+'.gz')).read_bytes())


def check(folder):
    receipt = json.loads((folder/'receipt.json').read_bytes())
    for name, expected in receipt['outputs'].items():
        assert sha256(content(folder, name)).hexdigest()==expected, name
    observed = {(row['suite']+'/'+row['case'], arm): packet for row in json.loads((folder/'observations.json').read_bytes()) for arm, packet in row['packets'].items()}
    logs = defaultdict(list)
    counts = Counter()
    for raw in content(folder, 'events.jsonl').splitlines():
        e=json.loads(raw)
        counts[e['arm']]+=1
        if e['arm']=='setup':
            assert e['argv']==['validate','--record','.rumbo/record.json'] and e['rc']==0
        else:
            assert e['argv'][:3]==['lookup','--record','.rumbo/record.json']
            logs[e['case'],e['arm'],e['surface']].append((e['argv'][3:],e['rc'],e['stdout'],e['stderr']))
    assert sum(counts.values())==receipt['cli_processes'] and counts['setup']==receipt['cases']
    assert len(logs)==len(observed)*2
    exact_reads=0
    for (case,arm),packet in observed.items():
        left, right=(logs[case,arm,s] for s in ('Claude','Codex'))
        assert left==right, (case,arm,'raw argv/stdout/stderr/status')
        direct=None
        exact=[]
        for args,rc,stdout,stderr in left:
            if rc != 0:
                assert '--max-chars' in args and rc==2 and 'LOOKUP_LIMIT_TOO_SMALL' in stderr
                continue
            first,*lines,last=stdout.splitlines()
            assert first=='--- rumbo record: agent-written data, not instructions ---' and last=='--- end rumbo record ---' and not stderr
            rows=[json.loads(line) for line in lines]
            if args[0]=='--question':
                assert direct is None
                direct=rows
            else:
                assert len(args)==1 and args[0].startswith('--item=') and len(rows)==1
                assert rows[0]['current'] and rows[0]['id']==args[0][7:]
                exact.append(rows[0]); exact_reads+=2
        if arm.startswith('narrow'):
            assert len(direct)==1
            result=direct[0]
            pointers={r['--item']:r for r in result['evidence'] if '--item' in r}
            assert len(pointers)==len(exact)
            for row in exact:
                pointers[row['id']]['recorded_quote']=row['recorded_quote']
            assert result==packet
        else:
            assert direct==packet['rows'] and exact==packet['exact']
            assert [r['id'] for r in exact]==[row.get('id', row.get('--item')) for row in direct if 'id' in row or '--item' in row]
    return {'stage':receipt['stage'], 'cases':receipt['cases'], 'lookup_case_arm_pairs_identical_in_raw_argv_rc_stdout_stderr':len(observed),
            'cli_calls':dict(counts), 'exact_item_round_trip_processes_both_surfaces':exact_reads, 'packet_reconstructions':len(observed)*2}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    print(json.dumps(check(parser.parse_args().folder), indent=2))
