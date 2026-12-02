"""Registration, dispatch and closure receipts for the local research bundle."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
B=Path(__file__).resolve().parent
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def hashes(d):
    return {str(p.relative_to(d)):digest(p) for p in sorted(d.rglob("*")) if p.is_file()}
def utc():
    return dt.datetime.now(dt.UTC).isoformat(timespec="microseconds")
def fixed(path,obj):
    with path.open('x') as f:
        f.write(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def log(path,obj):
    with path.open('a') as f:
        f.write(json.dumps(obj,ensure_ascii=False)+'\n')
def register(note):
    freeze=json.loads((B/'freeze.json').read_text())
    for name,h in freeze['sha256'].items():
        assert digest(B/name)==h
    names=['freeze.json','candidate.py','PROTOCOL.md','allocation.json','instructions.txt','render.py',
           'allocate.py','service.py','client.py','receipts.py','operations.py','score.py','pressure.py','STRESS-PROTOCOL.md','pressure-freeze.json']
    fixed(B/'registration.json',dict(registered_utc=utc(),author_release=note,
             source_sha256={n:digest(B/n) for n in names},rendered_sha256=hashes(B/'rendered')))
def start(readers):
    allowed=json.loads((B/'allocation.json').read_text())
    for reader in readers:
        assert reader in allowed
        log(B/'evidence'/'dispatch.jsonl',dict(reader=reader,dispatch_window_start_utc=utc(),
            agent_path='/root/selective_quote_view/load_'+reader,fork_turns='none',
            model='native default, no explicit model or sampling override'))
def returned(readers):
    for reader in readers:
        log(B/'evidence'/'returns.jsonl',dict(reader=reader,confirmation='Shift complete.',
            coordinator_receipt_logged_utc=utc()))
def close(extra):
    required=['evidence/events.jsonl','evidence/dispatch.jsonl','evidence/returns.jsonl',
       'evidence/scores.json','score.py','registration.json','replay.py']
    fixed(B/'closure.json',dict(closed_utc=utc(),operations_sha256=hashes(B/'evidence/operations'),sha256={n:digest(B/n) for n in required+extra}))
if __name__=='__main__':
    import sys
    cmd,*args=sys.argv[1:]
    if cmd=='register': register(args[0])
    elif cmd=='dispatch': start(args)
    elif cmd=='return': returned(args)
    elif cmd=='close': close(args)
    else: raise SystemExit('Unknown receipt.')
