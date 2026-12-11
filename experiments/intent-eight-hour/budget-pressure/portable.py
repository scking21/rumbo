"""Export or restore disjoint, immutable slices of the paired CLI output journal."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from pressure import connect, encode, prepare, sha
from display import summarize

HERE=Path(__file__).resolve().parent

def install(path,data):
    if path.exists():
        if path.read_bytes()!=data:raise ValueError(f'published contents disagree at {path}')
        return
    fd,temp=tempfile.mkstemp(prefix='.pending-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(data);out.flush();os.fsync(out.fileno())
        os.link(temp,path)
    finally:
        os.unlink(temp)
def export(args):
    folder=args.checkpoints/args.label
    src=sqlite3.connect((args.live/'pairs.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
    src.execute('begin')
    cfg=json.loads(src.execute("select v from meta where k='config'").fetchone()[0])
    prior=sorted(p for p in args.checkpoints.glob('*/snapshot.json') if p.parent.name<args.label)
    first=0 if not prior else json.loads(prior[-1].read_bytes())['stop']
    folder.mkdir(exist_ok=True,parents=True)
    if (folder/'snapshot.json').is_file():
        saved=json.loads((folder/'snapshot.json').read_bytes());assert saved['first']==first
        install_display(args, folder)
        print(json.dumps(saved));return
    rows=src.execute('select i,payload,chain from result where i>=? order by i',(first,))
    previous=sha(encode(cfg)) if first==0 else json.loads(prior[-1].read_bytes())['end_chain']
    start_chain=previous;raw=bytearray();stop=first
    for i,packed,chain in rows:
        assert i==stop
        payload=gzip.decompress(packed)
        assert sha(previous.encode()+payload)==chain
        raw.extend(encode({'i':i,'chain':chain,'payload':json.loads(payload)})+b'\n')
        previous=chain;stop+=1
    content=gzip.compress(bytes(raw),mtime=0)
    # A frozen increment may be read back after a publication or transport interruption.
    name='pairs.jsonl.gz'
    if (folder/name).exists():
        content=(folder/name).read_bytes()
        previous=start_chain;stop=first
        for l in gzip.decompress(content).splitlines():
            r=json.loads(l);assert r['i']==stop
            previous=sha(previous.encode()+encode(r['payload']));assert previous==r['chain'];stop+=1
    meta={'first':first,'stop':stop,'n':stop-first,'start_chain':start_chain,'end_chain':previous,'sha256':sha(content),'config':cfg}
    install(folder/name,content)
    install(folder/'snapshot.json',json.dumps(meta,sort_keys=True,indent=2).encode()+b'\n')
    install_display(args, folder)
    print(json.dumps(meta))

def install_display(args, folder):
    summary = summarize(args.checkpoints, args.label)
    install(folder / "display.json", json.dumps(summary, indent=2, sort_keys=True).encode() + b"\n")

def restore(args):
    if (args.out/'pairs.sqlite').exists():raise ValueError('Choose a fresh verification directory')
    args.out.mkdir(parents=True,exist_ok=True)
    db=connect(args.out/'pairs.sqlite'); stop=0; previous=None
    paths=sorted(args.checkpoints.glob('*/snapshot.json'))
    if not paths:raise ValueError('No exported increments')
    for p in paths:
        m=json.loads(p.read_bytes()); cfg=m['config']; content=(p.parent/'pairs.jsonl.gz').read_bytes()
        if previous is None:
            previous=sha(encode(cfg))
            db.execute("insert into meta values('config',?)",(encode(cfg).decode(),))
        assert m['first']==stop and m['start_chain']==previous and sha(content)==m['sha256']
        for line in gzip.decompress(content).splitlines():
            v=json.loads(line);data=encode(v['payload']);assert v['i']==stop
            previous=sha(previous.encode()+data);assert previous==v['chain']
            db.execute('insert into result values(?,?,?)',(stop,gzip.compress(data,mtime=0),previous));stop+=1
        assert stop==m['stop'] and previous==m['end_chain']
    db.commit();db.close();prepare(args.repo,args.out)
    print(f'Restored {stop} pairs across {len(paths)} increments.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    command=parser.add_subparsers(dest='action',required=True)
    a=command.add_parser('export');a.add_argument('--live',type=Path,required=True);a.add_argument('--label',required=True)
    b=command.add_parser('restore');b.add_argument('--out',type=Path,required=True);b.add_argument('--repo',type=Path,default=HERE.parents[2])
    for cmd in (a,b):cmd.add_argument('--checkpoints',type=Path,default=HERE/'checkpoints')
    args=parser.parse_args();(export if args.action=='export' else restore)(args)
