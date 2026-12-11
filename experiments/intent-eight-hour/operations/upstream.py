"""Read upstream state at a checkpoint and compare lookup behavior on a changed main."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from upstream_branches import snapshot, changes as branch_changes

BASE='38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a'
CAND='fbe37eb821f1b5be944548f9ade056c4cfa24141'
LAB=Path(__file__).resolve().parents[1]
REPO=LAB.parents[1]
SINCE='2026-12-02T09:53:57Z'
def command(args,cwd=REPO):
    return subprocess.check_output([str(x) for x in args],cwd=cwd,timeout=35)
def api(endpoint):
    return json.loads(command(['gh','api','repos/scking21/rumbo/'+endpoint]))
def git(*args):
    return command(['git',*args])
def statuses(sha):
    return [{k:r[k] for k in ('name','status','conclusion','html_url')} for r in api(f'commits/{sha}/check-runs?per_page=100')['check_runs']]
def experiments(sha):
    objects={BASE:'starting_main',CAND:'candidate',sha:'updated_main'}
    records=[]; runtime='rumbo/scripts/record.py'
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)
        helpers={}
        for commit,name in objects.items():
            helpers[name]=d/(name+'.py');helpers[name].write_bytes(git('show',commit+':'+runtime))
        for line in (LAB/'budget-pressure/questions.jsonl').read_bytes().splitlines():
            case=json.loads(line);item={'id':'entry-1','status':'commitment','text':case['focus'],'quote':case['record_quote']}
            path=d/'record.json';path.write_text(json.dumps({'version':1,'items':[item],'objective':{'text':'Recover a decision','quote':'Help me find the decision.'},'checks':[]}))
            for name,helper in helpers.items():
                run=subprocess.run([sys.executable,'-B',str(helper),'lookup','--record',str(path),'--question',case['question'],'--max-chars','1500'],cwd=d,text=True,capture_output=True,timeout=15)
                records.append({'id':case['id'],'version':name,'rc':run.returncode,'stdout_sha256':hashlib.sha256(run.stdout.encode()).hexdigest(),'stderr':run.stderr,'stdout':run.stdout})
    pairs={}
    for item in records:pairs.setdefault(item['id'],{})[item['version']]=item['stdout_sha256']
    return {'n':len(pairs),'differing_base_candidate':sum(v['starting_main']!=v['candidate'] for v in pairs.values()),'differing_base_updated':sum(v['starting_main']!=v['updated_main'] for v in pairs.values()),'outputs':records}
def inspect(sample):
    utc=datetime.now(timezone.utc).isoformat()
    main=api('git/ref/heads/main')['object']['sha']
    branch_window=None
    before=LAB/'registration/branch-heads-before-check.json'
    if before.is_file():
        branch_window=branch_changes(json.loads(before.read_text()),snapshot())
    compare=api(f'compare/{BASE}...{main}')
    changes=[r['filename'] for r in compare.get('files',[])]
    relevant=[x for x in changes if x.startswith(('rumbo/','openai-plugin/','scripts/','schemas/','tests/'))]
    prs=api('pulls?state=all&sort=updated&direction=desc&per_page=100')
    recent=[{'number':p['number'],'title':p['title'],'url':p['html_url'],'base':p['base']['ref'],'head':p['head']['sha'],'updated':p['updated_at'],'merged':p['merged_at'],'state':p['state'],'draft':p['draft']} for p in prs if p['number']!=86 and p['updated_at']>=SINCE]
    open_prs=[{'number':p['number'],'title':p['title'],'url':p['html_url'],'head':p['head']['sha'],'updated':p['updated_at']} for p in prs if p['state']=='open' and p['number']!=86]
    result={'checked_utc':utc,'starting_main':BASE,'current_main':main,'comparison':compare['status'],'ahead_by':compare['ahead_by'],'behind_by':compare['behind_by'],'commit_titles':[{'sha':c['sha'],'title':c['commit']['message'].splitlines()[0]} for c in compare['commits']],'files':changes,'possible_product_overlap':relevant,'other_prs_updated_since_start':recent,'open_prs':open_prs,'main_ci':statuses(main)}
    if branch_window is not None:
        result['branch_window']=branch_window
    if sample and relevant and main!=BASE:
        git('fetch','--quiet','origin','main')
        result['compatibility_lookup']=experiments(main)
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--replay-overlap',action='store_true')
    a=p.parse_args();r=inspect(a.replay_overlap);a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x') as f:json.dump(r,f,indent=2);f.write('\n')
    print(r['checked_utc'],r['current_main'],r['comparison'],len(r['other_prs_updated_since_start']))
