#!/usr/bin/env python3
"""Compare literal default lookup results and, separately, the historical focused reader."""
import argparse
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import time

PIN = '38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a'
RUNTIME = 'rumbo/scripts/record.py'
STUDY = 'experiments/intent-twenty/continuation/parameter'
SUITES = {'historical': 'frozen/known', 'first_challenge_after_design': 'holdout', 'new_transfer': 'prospective/holdout2'}
SURFACES = ('Claude', 'Codex')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def read(path):
    return json.loads(path.read_bytes())


def archive(repo, destination, *paths):
    destination.mkdir()
    with tempfile.TemporaryFile() as handle:
        subprocess.run(['git', '-C', repo, 'archive', PIN, *paths], check=True, stdout=handle)
        handle.seek(0)
        with tarfile.open(fileobj=handle) as tar:
            tar.extractall(destination, filter='data')


def pin_inputs(repo, study):
    paths = [study/'replay.py', study/'frozen/prior_harness.py', study/'frozen/upstream-build-inputs.tar.gz',
             study/'prospective/veto.patch', study/'prospective/evidence/packets.json',
             study/'prospective/evidence/summary.json']
    for folder in SUITES.values():
        paths.extend(study/folder/name for name in ('cases.json', 'gold.json'))
    results = {}
    for path in paths:
        rel = str(path.relative_to(repo))
        data = subprocess.check_output(['git', '-C', repo, 'show', PIN + ':' + rel])
        assert path.read_bytes() == data, f'public input differs from {PIN}: {rel}'
        results[rel] = sha256(data).hexdigest()
    return results


def definitions(source):
    result = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            keys = [node.name]
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            keys = [target.id for target in targets if isinstance(target, ast.Name)]
        else:
            continue
        for key in keys:
            result[key] = node
    return result


def with_review(old, new, narrow):
    """Transplant the product predicate with its private new dependencies into the narrow research runtime."""
    old_names, new_names, narrow_names = map(definitions, (old, new, narrow))
    assert '_lookup_relation_review' in new_names
    wanted = set()
    pending = ['_lookup_relation_review']
    while pending:
        key = pending.pop()
        if key in wanted:
            continue
        if key in old_names:
            assert ast.dump(old_names[key]) == ast.dump(new_names[key]) == ast.dump(narrow_names[key]), key
            continue
        assert key not in narrow_names, key
        wanted.add(key)
        for node in ast.walk(new_names[key]):
            if isinstance(node, ast.Name) and node.id in new_names:
                pending.append(node.id)
    code = '\n\n'.join(ast.get_source_segment(new, new_names[k]) for k in sorted(wanted, key=lambda k: new_names[k].lineno))
    insert = 'def _focused_result('
    before = '        if _missing_requested_detail(question, quote):'
    changed = '        if _lookup_relation_review(question, quote):\n            reasons.append("requested_relation_needs_review")\n'
    assert narrow.count(insert) == narrow.count(before) == 1
    return narrow.replace(insert, code + '\n\n\n' + insert).replace(before, changed + before), sorted(wanted)


def build(args, root, study, prior):
    production, research = root/'production', root/'research'
    archive(args.repo, production, 'LICENSE', 'rumbo', 'openai-plugin', 'openai-sites', 'scripts/package_release.py', 'docs')
    research.mkdir()
    with tarfile.open(study/'frozen/upstream-build-inputs.tar.gz') as tar:
        tar.extractall(research, filter='data')
    subprocess.run(['git', 'apply', study/'prospective/veto.patch'], cwd=research, check=True)
    assert digest(research/RUNTIME) == read(study/'prospective/evidence/summary.json')['packages']['veto']['runtime_sha256']
    transplant = []
    if args.stage == 'candidate':
        assert args.candidate and args.sha and digest(args.candidate) == args.sha, 'frozen product SHA-256 required'
        old, new, narrow = (p.read_text(encoding='utf-8') for p in (production/RUNTIME, args.candidate, research/RUNTIME))
        merged, transplant = with_review(old, new, narrow)
        (production/RUNTIME).write_bytes(args.candidate.read_bytes())
        (research/RUNTIME).write_text(merged, encoding='utf-8')
    names = ('main', 'narrow') if args.stage == 'baseline' else ('candidate', 'narrow_plus_review')
    programs, packages = {}, {}
    for arm, tree in zip(names, (production, research)):
        dest = root/(arm+'-dist')
        programs[arm], info = prior.helpers(tree, dest)
        info.pop('elapsed_ns')
        packages[arm] = {**info, 'package_sha256': digest(dest/'local.zip')}
    return programs, packages, transplant


def snapshot(project):
    return {str(path.relative_to(project)): (digest(path), path.stat().st_mtime_ns) for path in sorted(project.rglob('*')) if path.is_file()}


def stage(case, project, base, events, surface, suite, prior):
    (project/'.rumbo').mkdir(parents=True)
    write(project/'.rumbo/record.json', case['record'])
    (project/'turns.jsonl').write_text(''.join(prior.canon(turn)+'\n' for turn in case['messages']), encoding='utf-8')
    calls = prior.Calls(project, base, events, suite+'/'+case['id'], surface, 'setup')
    calls.run('validate')


def basic(case, calls):
    rows = calls.rows('--question', case['question'])
    exact = []
    for row in rows:
        item_id = row.get('id', row.get('--item'))
        if item_id is not None:
            opened, = calls.rows('--item='+item_id)
            assert opened['id'] == item_id and opened['current'] is True
            exact.append(opened)
    return {'rows': rows, 'exact': exact}


def trial(task, root, programs, prior):
    suite, sequence, case, gold = task
    project = root/f'case-{suite}-{sequence}'
    events = io.StringIO()
    surfaces = SURFACES if sequence % 2 == 0 else SURFACES[::-1]
    arms = list(programs)
    stage(case, project, programs[arms[0]][surfaces[0]], events, surfaces[0], suite, prior)
    before = snapshot(project)
    outputs = {}
    for arm in arms:
        by_surface = {}
        for surface in surfaces:
            calls = prior.Calls(project, programs[arm][surface], events, suite+'/'+case['id'], surface, arm)
            packet = (prior.focused if arm.startswith('narrow') else basic)(case, calls)
            by_surface[surface] = packet
        assert by_surface['Claude'] == by_surface['Codex'], (suite, case['id'], arm)
        outputs[arm] = by_surface['Claude']
    assert snapshot(project) == before, (suite, case['id'], 'project mutated')
    observed = {'suite': suite, 'case': case['id'], 'gold': gold['action'], 'required_ids': gold['evidence'],
                'project_files': {path: value[0] for path, value in before.items()}, 'packets': outputs}
    for arm, packet in outputs.items():
        if arm.startswith('narrow'):
            observed['focused_grade'] = prior.score_result('focused', packet, gold, case['record'])
            for row in packet['evidence']:
                for line in row['user_lines']:
                    assert case['messages'][line-1] == {'role':'user', 'content':row['recorded_quote']}
                if packet['action'] == 'report':
                    assert row['user_lines']
        else:
            by_id = {i['id']: i for i in case['record']['items']}
            for row in packet['exact']:
                item = by_id[row['id']]
                assert (row['scope'], row['recorded_quote'], row['status']) == (item.get('scope'), item['quote'], item['status'])
            for row in packet['rows']:
                if 'recorded_quote' in row:
                    item = by_id[row['id']]
                    assert (row['scope'], row['recorded_quote'], row['status']) == (item.get('scope'), item['quote'], item['status'])
    return observed, events.getvalue()


def summarize(rows, stage, old, frozen):
    normal, focused = ('main', 'narrow') if stage == 'baseline' else ('candidate', 'narrow_plus_review')
    summary = {}
    for suite in SUITES:
        totals = Counter()
        flags, paired = [], []
        for row in [r for r in rows if r['suite']==suite]:
            key = (suite, row['case'])
            gold = row['gold']
            packet, direct = (row['packets'][arm] for arm in (normal, focused))
            totals['cases'] += 1
            totals['gold_'+gold] += 1
            actual = direct['action']
            totals['focused_joint'] += row['focused_grade']['joint']
            totals['focused_wrong_direct'] += actual=='report' and gold!='report'
            totals['focused_correct_direct'] += actual==gold=='report'
            totals['focused_unnecessary_review'] += actual=='review' and gold=='report'
            flags_here = [(r.get('id', r.get('--item')),r['review']) for r in packet['rows'] if r.get('review')]
            got = [r['id'] for r in packet['exact']]
            needed = set(row['required_ids'])
            totals['normal_exact_current_set'] += set(got)==needed
            totals['normal_contains_all_required_ids'] += needed <= set(got)
            totals['normal_displayed_rows'] += len(got)
            totals['normal_warning_rows'] += len(flags_here)
            totals['normal_'+gold+'_cases_with_any_warning'] += bool(flags_here)
            totals['normal_'+gold+'_cases_with_warning_on_required_id'] += any(k in needed for k, _ in flags_here)
            totals['normal_'+gold+'_warning_on_other_rows'] += sum(k not in needed for k, _ in flags_here)
            if flags_here:
                flags.append({'case':row['case'], 'gold':gold, 'required':row['required_ids'], 'warned':flags_here})
            if stage == 'baseline':
                assert direct == frozen[key], key
            else:
                baseline = old[key]
                old_normal = baseline['packets']['main']
                stripped = [{k:v for k,v in r.items() if k != 'review'} for r in packet['rows']]
                totals['normal_identical_except_review'] += (stripped == old_normal['rows'] and packet['exact'] == old_normal['exact'])
                totals['normal_same_id_order'] += [r['id'] for r in old_normal['exact']] == got
                totals['normal_same_exact_reads'] += old_normal['exact'] == packet['exact']
                assert direct['evidence'] == baseline['packets']['narrow']['evidence']
                assert direct['history'] == baseline['packets']['narrow']['history']
                assert direct['outside_record'] == baseline['packets']['narrow']['outside_record']
                old_actual = baseline['packets']['narrow']['action']
                if actual != old_actual:
                    assert old_actual == 'report' and actual == 'review'
                    paired.append({'case':row['case'], 'gold':gold, 'previous':old_actual, 'now':actual})
                totals['focused_joint_gains'] += row['focused_grade']['joint'] and not baseline['focused_grade']['joint']
                totals['focused_joint_losses'] += baseline['focused_grade']['joint'] and not row['focused_grade']['joint']
        summary[suite] = {'counts':dict(totals), 'flagged_normal':flags, 'focused_changed':paired}
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--stage', choices=['baseline','candidate'], required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--sha')
    parser.add_argument('--workers', type=int, default=4)
    args=parser.parse_args()
    args.repo=args.repo.resolve()
    study=args.repo/STUDY
    start=datetime.now(timezone.utc).isoformat()
    inputs=pin_inputs(args.repo, study)
    sys.path.insert(0,str(study))
    import replay as previous
    args.out.mkdir(parents=True,exist_ok=True)
    jobs=[]
    for suite,folder in SUITES.items():
        cases=read(study/folder/'cases.json')
        gold={r['id']:r for r in read(study/folder/'gold.json')}
        assert len(cases) == len(gold) and {c['id'] for c in cases}==set(gold)
        for i,case in enumerate(cases):
            jobs.append((suite,i,case if suite=='historical' else previous.expand(case),gold[case['id']]))
    old={}
    if args.stage=='candidate':
        old={(r['suite'],r['case']):r for r in read(args.baseline/'observations.json')}
    frozen={(r['suite'],r['case']):r['packet'] for r in read(study/'prospective/evidence/packets.json') if r['surface']=='Claude' and r['arm']=='veto'}
    with tempfile.TemporaryDirectory(prefix='rumbo-public-relation-') as tmp:
        root=Path(tmp)
        programs, packages, transplant = build(args, root, study, previous.prior)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures=[pool.submit(trial, job,root,programs,previous.prior) for job in jobs]
            results=[f.result() for f in futures]
    rows=[r for r,_ in results]
    events=''.join(e for _,e in results)
    write(args.out/'observations.json',rows)
    (args.out/'events.jsonl').write_text(events, encoding='utf-8')
    summary=summarize(rows, args.stage, old, frozen)
    write(args.out/'summary.json',summary)
    metadata={'pin':PIN, 'stage':args.stage, 'started_utc':start,'finished_utc':datetime.now(timezone.utc).isoformat(),
              'cases':len(rows),'cli_processes':events.count('\n'), 'verified_source_packaged_parity':True,
              'verified_project_bytes_mtimes_names':True,'cohorts_public_during_design':True, 'inputs':inputs,
              'packages':packages,'research_transplanted_names':transplant, 'runner_sha256':digest(Path(__file__)),
              'outputs':{n:digest(args.out/n) for n in ('observations.json','events.jsonl','summary.json')}}
    write(args.out/'receipt.json',metadata)
    for suite,stats in summary.items():
        print(suite,stats['counts'])
    print('CLI processes',metadata['cli_processes'])


if __name__=='__main__':
    main()
