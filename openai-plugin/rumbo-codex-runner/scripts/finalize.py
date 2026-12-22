"""Read-only finalizer. No writes, removals, subprocesses, user data or event-input processing."""
import argparse
import hashlib
import json
import os
import re
import stat
import time
import sys

FILES=frozenset(('.codex-plugin/plugin.json','hooks/hooks.json','README.md','scripts/runner.py',
                 'scripts/finalize.py','skills/observe-codex-run/SKILL.md','LICENSE'))

def read(root, name):
    # Directory-relative walks do not follow a changed package entry to an unrelated file.
    fd=os.dup(root)
    try:
        parts=name.split('/')
        for piece in parts[:-1]:
            nxt=os.open(piece,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=nxt
        leaf=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(leaf,'rb') as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size>131072:raise ValueError('unsafe input')
            b=f.read(131073)
            if len(b)>131072:raise ValueError('oversize input')
            return b
    finally:os.close(fd)

def integrity():
    try:
        root=os.open(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            expected=json.loads(read(root,'integrity.json'))
            if set(expected)!=FILES or any(not isinstance(v,str) or len(v)!=64 for v in expected.values()):raise ValueError('invalid inventory')
            for p in sorted(FILES):
                if hashlib.sha256(read(root,p)).hexdigest()!=expected[p]:raise ValueError('payload mismatch')
        finally:os.close(root)
    except (OSError,ValueError,TypeError,AttributeError):
        print('Rumbo: runner package integrity could not be verified.',file=sys.stderr);return 1
    return 0

class Hold(Exception):pass
def guard(test,reason):
    if not test:raise Hold(reason)
def strict_json(b):
    def pairs(xs):
        obj={}
        for k,v in xs:guard(k not in obj,'bad_record');obj[k]=v
        return obj
    v=json.loads(b,object_pairs_hook=pairs);guard(isinstance(v,dict),'bad_record');return v

def private_dir(fd):
    st=os.fstat(fd);guard(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and st.st_mode&0o022==0,'unsafe_directory')
def fixed_read(fd, name, limit):
    leaf=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    with os.fdopen(leaf,'rb') as f:
        st=os.fstat(f.fileno());guard(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and
            st.st_mode&0o022==0 and st.st_nlink==1 and st.st_size<=limit,'unsafe_file')
        b=f.read(limit+1);end=os.fstat(f.fileno())
        guard(len(b)<=limit and (st.st_size,st.st_mtime_ns,st.st_ctime_ns)==(end.st_size,end.st_mtime_ns,end.st_ctime_ns),'file_changed')
        return b

def eligibility(where,pin,owner,run):
    """Read only a privately owned QA subtree; never returns an OS deletion capability."""
    for ident in (owner,run):guard(isinstance(ident,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}',ident),'invalid_identity')
    guard(isinstance(pin,str) and re.fullmatch(r'[a-f0-9]{64}',pin),'invalid_pin')
    guard(isinstance(where,str) and os.path.isabs(where) and not where.startswith('//') and where!='/'
          and os.path.normpath(where)==where,'invalid_root')
    flags=os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY
    held=[]
    def op(path,fd=None):
        child=os.open(path,flags,dir_fd=fd);held.append(child);return child
    try:
        fd=op('/')
        for segment in where.split('/')[1:]:fd=op(segment,fd)
        private_dir(fd);meta=op('.rumbo-cleanup',fd);private_dir(meta)
        def signed(f,name,digest,limit=131072):
            b=fixed_read(f,name,limit);guard(hashlib.sha256(b).hexdigest()==digest,'digest_mismatch');return b
        m=strict_json(signed(meta,'manifest.json',pin))
        common={'owner','run','revision','resource','resource_sha256'}
        guard(set(m)==common|{'schema','evidence','approved_for','issued_at','expires_at','evidence_sha256','state_sha256'}
              and type(m['schema']) is int and m['schema']==1 and m['approved_for']=='eligibility_only','bad_manifest')
        guard((m['owner'],m['run'])==(owner,run) and isinstance(m['revision'],str) and
              re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}',m['revision']),'identity_mismatch')
        now=int(time.time())
        guard(all(type(m[k]) is int for k in ('issued_at','expires_at')) and
              m['issued_at']<=now<m['expires_at']<=m['issued_at']+1800,'expired_manifest')
        def filename(key,group):
            v=m[key];guard(isinstance(v,str) and re.fullmatch(group+r'/[A-Za-z0-9][a-zA-Z0-9_.-]{0,99}',v),'out_of_scope')
            return v.split('/',1)[1]
        asset=filename('resource','disposable');proof=filename('evidence','retained')
        for key in ('resource_sha256','evidence_sha256','state_sha256'):guard(isinstance(m[key],str) and re.fullmatch('[a-f0-9]{64}',m[key]),'invalid_digest')
        state=strict_json(signed(meta,'state.json',m['state_sha256']))
        guard(set(state)==common|{'phase','ownership','cleanup','checked_at'} and all(state[k]==m[k] for k in common),'state_mismatch')
        guard(state['phase']=='finished','not_finished');guard(state['ownership']=='exclusive','shared_resource')
        guard(state['cleanup']=='pending','already_active_or_handled')
        guard(type(state['checked_at']) is int and now-300<=state['checked_at']<=now,'stale_owner_state')
        kept=op('retained',meta);private_dir(kept);disposable=op('disposable',meta);private_dir(disposable)
        evidence=strict_json(signed(kept,proof,m['evidence_sha256']))
        guard(set(evidence)==common|{'status','check'} and all(evidence[k]==m[k] for k in common)
              and evidence['status']=='verified' and evidence['check']=='artifact-readback','retained_evidence_mismatch')
        signed(disposable,asset,m['resource_sha256'],8*1024*1024)
        signed(meta,'state.json',m['state_sha256']);signed(meta,'manifest.json',pin)
        return {'status':'eligible_for_separate_action','deleted':False,'deletion_authorized':False}
    finally:
        for f in reversed(held):os.close(f)
def check(options):
    try:return eligibility(*options)
    except Hold as e:return {'status':'hold','reason':str(e),'deleted':False,'deletion_authorized':False}
    except (OSError,ValueError,TypeError,KeyError,RecursionError):return {'status':'hold','reason':'missing_invalid_or_linked_input','deleted':False,'deletion_authorized':False}
def main():
    if len(sys.argv)>1:
        parser=argparse.ArgumentParser(description='Read-only eligibility check for a specifically approved disposable QA resource.')
        parser.add_argument('mode',choices=['cleanup'])
        for n in ('root','pin','owner','run'):parser.add_argument('--'+n,required=True)
        a=parser.parse_args();r=check((a.root,a.pin,a.owner,a.run));print(json.dumps(r,sort_keys=True))
        return int(r['status']=='hold')
    if integrity():return 1
    options=[os.getenv('RUMBO_QA_CLEANUP_'+k) for k in ('ROOT','PIN','OWNER','RUN')]
    if any(v is not None for v in options):
        result=check(options)
        # Non-blocking SessionEnd; stderr is advisory, never an authorization or command.
        print('Rumbo QA cleanup eligibility: '+result['status']+'; no files removed.',file=sys.stderr)
        return int(result['status']=='hold')
    return 0
if __name__=='__main__':raise SystemExit(main())
