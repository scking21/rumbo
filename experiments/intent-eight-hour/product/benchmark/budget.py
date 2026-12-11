#!/usr/bin/env python3
"""Check whether optional review text changes the original evidence at supported display boundaries."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile

PIN='38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a'
RUNTIME='rumbo/scripts/record.py'
FOLDERS=('frozen/known','holdout','prospective/holdout2')


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def public_cases(repo):
    for folder in FOLDERS:
        path=f'experiments/intent-twenty/continuation/parameter/{folder}/cases.json'
        raw=subprocess.check_output(['git','-C',repo,'show',PIN+':'+path]);cases=json.loads(raw)
        for c in cases:
            if folder=='frozen/known':
                items=c['record'].get('items',[])
            else:
                items=[dict(item,status='authorized') for item in c['items']]
            yield c['id'],c['question'],items


def run(args):
    assert sha256(args.candidate.read_bytes()).hexdigest()==args.sha
    with tempfile.TemporaryDirectory() as folder:
        stock=Path(folder)/'stock.py'
        stock.write_bytes(subprocess.check_output(['git','-C',args.repo,'show',PIN+':'+RUNTIME]))
        old=load(stock,'old');new=load(args.candidate,'new')
        counts=Counter();warnings=Counter()
        for case,question,items in public_cases(args.repo):
            ranked,origins=old._lookup_rank(items, old._item_replacements(items), question)
            limits=[*range(0,1501), 1501,1600,2048,3000,8192]
            for limit in limits:
                previous=old._lookup_question_rows(ranked,origins,limit)
                current=new._lookup_question_rows(ranked,origins,limit,question)
                assert (previous is None)==(current is None),(case,limit)
                counts['limits_checked']+=1
                if current is None:
                    counts['too_small_for_both']+=1
                    continue
                display='\n'.join([new.RECORD_BEGIN,*current,new.RECORD_END,''])
                assert len(display)<=limit,(case,limit)
                counts['successful_views']+=1
                if current==previous:
                    counts['byte_identical_views']+=1
                    continue
                assert len(current)==len(previous)
                for was,now in zip(previous,current):
                    if was==now:
                        continue
                    r=json.loads(now);assert isinstance(r.pop('review'),str)
                    assert new._display_json(r)==was,(case,limit)
                counts['views_differing_only_by_added_review']+=1
                warnings[case]+=1
            counts['cases']+=1
    return {'pin':PIN,'candidate_sha256':args.sha,'scope':'Direct helper calls on each public question and its normal retrieval ranking, every integer budget 0–1500 and 1501, 1600, 2048, 3000, 8192 characters.',
            'counts':dict(counts),'cases_with_any_changed_budget':dict(warnings),'runner_sha256':sha256(Path(__file__).read_bytes()).hexdigest()}


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--sha',required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
