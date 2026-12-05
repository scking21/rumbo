"""Publish eight bounded research checkpoints to the existing experiment branch."""
import argparse
from datetime import datetime,timezone
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parents[1]
BRANCH = 'codex/intent-eight-hour-dec02'
PROJECT = 'scking21/rumbo'
LABELS = [f'{h:02}49' for h in range(10,17)]+['1750']

def when(label, seconds=0):
    return datetime.fromisoformat(f'2026-12-02T{label[:2]}:{label[2:]}:00+00:00').timestamp()+seconds
def utc():
    return datetime.now(timezone.utc).isoformat()
def command(args, cwd=None, timeout=65):
    result=subprocess.run([str(v) for v in args],cwd=cwd,text=True,capture_output=True,timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'{args[0]} {args[1]} (exit {result.returncode}): {result.stderr[-1500:]}')
    return result.stdout.strip()
def git(*args):
    return command(['git','-C',REPO,*args])
def pr():
    v=json.loads(command(['gh','api','repos/'+PROJECT+'/pulls/86']))
    if v['state']!='open' or v['head']['ref']!=BRANCH or v['base']['ref']!='main':
        raise ValueError('Unexpected PR state or identity')
    return v
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    pending=path.with_suffix('.pending')
    pending.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    os.replace(pending,path)
def pull_pressure(scratch,label):
    ck=LAB/'budget-pressure/checkpoints'/label
    if (ck/'audit.json').is_file():
        return json.loads((ck/'audit.json').read_text())
    source=LAB/'budget-pressure'
    command([sys.executable,'-B','portable.py','export','--label',label,'--live',scratch/'pressure'],cwd=source)
    with tempfile.TemporaryDirectory(prefix='rumbo-pressure-') as name:
        restored=Path(name)
        command([sys.executable,'-B','portable.py','restore','--out',restored,'--repo',REPO],cwd=source)
        audit=json.loads(command([sys.executable,'-B','pressure.py','audit','--out',restored,'--sample'],cwd=source))
    write(ck/'audit.json',audit)
    return audit
def publish(scratch,label,deadline):
    out=scratch/'branch-publisher'
    receipt=out/(label+'.json')
    if receipt.exists():return
    pressure=pull_pressure(scratch,label)
    long=LAB/'longitudinal/checkpoints'/label
    marker=long/'manifest.json'
    while time.time()<deadline-45 and (not marker.exists() or (label=='1750' and not (long/'final/AUDIT.json').exists())):
        time.sleep(min(3,max(.01,deadline-45-time.time())))
    # The two measured workloads are independent. Publish whatever closed correctly.
    has_long=marker.exists() and (label!='1750' or (long/'final/AUDIT.json').exists())
    if time.time()>=deadline-8:raise TimeoutError('No publication time remains for this checkpoint')
    snap={'asof_utc':utc(),'label_utc':label,'pressure':pressure,'longitudinal_received':has_long}
    paths=[LAB/'budget-pressure/checkpoints'/label]
    if has_long:
        paths.append(long)
        snap['longitudinal']=json.loads((long/'progress.json').read_bytes())
    summary=LAB/'hourly'/(label+'.json')
    # One immutable point per stage, even if a previous push was interrupted.
    if not summary.exists():write(summary,snap)
    paths.append(summary)
    with (scratch/'publish.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if git('branch','--show-current')!=BRANCH:raise ValueError('Unexpected worktree branch')
        before=pr()
        git('fetch','--quiet','origin',BRANCH)
        remote=git('rev-parse','origin/'+BRANCH)
        if remote!=before['head']['sha']:raise ValueError('Remote changed while reading; retry')
        ancestor=subprocess.run(['git','-C',str(REPO),'merge-base','--is-ancestor',remote,'HEAD']).returncode
        if ancestor:
            git('merge','--ff-only',remote)
        relative=[str(p.relative_to(REPO)) for p in paths]
        git('add','--',*relative)
        if git('diff','--cached','--name-only','--',*relative):
            git('commit','--only','-qm',f'Publish verified {label} UTC intent-study checkpoint','--',*relative)
        head=git('rev-parse','HEAD')
        for rel in relative:
            git('rev-parse',head+':'+rel)
        git('push','origin','HEAD:refs/heads/'+BRANCH)
        actual=pr()
        if actual['head']['sha']!=head:
            raise ValueError('Published head changed before verification')
        write(receipt,{'verified_utc':utc(),'commit':head,'head':actual['head']['sha'],'longitudinal':has_long,
                       'url':f'https://github.com/{PROJECT}/blob/{head}/{summary.relative_to(REPO)}'})
        print(label,head,has_long,flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--scratch',type=Path,required=True)
    args=p.parse_args();scratch=args.scratch.resolve();out=scratch/'branch-publisher';out.mkdir(exist_ok=True,parents=True)
    with (out/'owner.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for label in LABELS:
            fire=when(label,80 if label!='1750' else 20)
            deadline=when(label,285 if label!='1750' else 214)
            while time.time()<fire:
                time.sleep(min(40,fire-time.time()))
            while time.time()<deadline-8:
                try:
                    publish(scratch,label,deadline)
                    break
                except Exception as exc:
                    print(label,utc(),repr(exc),flush=True)
                    time.sleep(min(8,max(.05,deadline-time.time())))
if __name__=='__main__':main()
