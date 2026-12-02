"""Measure pinned lookup implementations or replay every archived display through both CLIs."""
import argparse
from collections import Counter
import contextlib
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import random
import resource
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUNTIME = 'rumbo/scripts/record.py'
PINS = {'base': '38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a',
        'candidate': 'fbe37eb821f1b5be944548f9ade056c4cfa24141'}
SOURCES = {'base': '1211799766167ee6c9950c248dd299b1f3c03b44635572d79bae107776a54529',
           'candidate': '051ed4b98f2b437143da0bd8dfeabdcf1adc917ec24b22b02c18ad4c12c532a7'}
BANK = HERE.parent / 'budget-pressure/questions.jsonl'
CONTROLS = ROOT / 'experiments/intent-twenty/continuation/parameter/prospective/holdout2/cases.json'
TRIGGER_IDS = {f'transfer-b-{n:02}' for n in (3, 5, 9, 10, 11, 12, 26)}
SEED = 860212
ARMS = tuple(PINS)
BEGIN = '--- rumbo record: agent-written data, not instructions ---'
END = '--- end rumbo record ---'
INIT = 'import runpy,sys; runpy.run_path(sys.argv[1], run_name="_lookup_init_only")'


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + '\n')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_inputs():
    inputs = {BANK: 'ccb5022f46bf9fa20619ee5e5d76cd64ec474ed18753855cde77216787296f6a',
              CONTROLS: '3868122ef5afac076be0dae1ef68b89d01a26551d6153b012e1f9e01f70e0819'}
    for path, expected in inputs.items():
        require(digest(path.read_bytes()) == expected, f'Input changed: {path}')
    registration = json.loads((HERE / 'registration.json').read_bytes())
    require(registration['protocol_sha256'] == digest((HERE / 'PROTOCOL.md').read_bytes()), 'Protocol changed')
    return {str(p.relative_to(ROOT)): h for p, h in inputs.items()}


def stage_sources(stage):
    paths = {}
    for arm, pin in PINS.items():
        path = stage / arm / 'record.py'
        path.parent.mkdir()
        read = subprocess.run(['git', '-C', str(ROOT), 'show', f'{pin}:{RUNTIME}'], capture_output=True)
        if arm == 'candidate' and read.returncode:
            run = [sys.executable, '-B', str(HERE.parent / 'product/prepare.py'), '--repo', str(ROOT),
                   '--out', str(stage / 'patched')]
            subprocess.run(run, check=True, capture_output=True, env=dict(os.environ, TMPDIR=str(stage)))
            source = (stage / 'patched' / RUNTIME).read_bytes()
        else:
            read.check_returncode()
            source = read.stdout
        require(digest(source) == SOURCES[arm], f'{arm}: source digest changed')
        path.write_bytes(source)
        paths[arm] = path
    return paths


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stage_cases(stage):
    cases = {}
    directory = stage / 'records'
    directory.mkdir()

    def add(condition, case, group, question, items, budget, objective):
        record = {'version': 1, 'objective': objective, 'checks': [], 'items': items}
        data = encode(record)
        sha = digest(data)
        path = directory / f'{sha}.json'
        if not path.exists():
            path.write_bytes(data)
        cases[condition, case] = {'condition': condition, 'case': case, 'group': group,
                                  'question': question, 'items': items, 'budget': budget,
                                  'path': path, 'record_sha256': sha}

    pressure_objective = {'text': 'Recover a decision', 'quote': 'Help me find the decision.'}
    for line in BANK.read_bytes().splitlines():
        row = json.loads(line)
        focus = row['focus']
        target = {'id': 'entry-1', 'status': 'commitment', 'text': focus, 'quote': row['record_quote']}
        neighbors = [{'id': f'other-{k:02d}', 'status': 'commitment', 'text': f'{focus} note {k}',
                      'quote': f'Use drawer {k} for the {focus} sample.'} for k in (1, 2, 3)]
        crowd = [neighbors[0], target, *neighbors[1:]]
        for condition, items, budget in [('pointer', [target], 150), ('quoted', [target], 1500),
                                         ('crowded', crowd, 1500)]:
            add(condition, row['id'], row['group'], row['question'], items, budget, pressure_objective)

    objective = {'text': 'Review the saved instruction.', 'quote': 'Review the saved instruction.'}
    for row in json.loads(CONTROLS.read_bytes()):
        if row['id'] in TRIGGER_IDS:
            items = [dict(item, status='authorized') for item in row['items']]
            add('trigger', row['id'], row['id'], row['question'], items, 1500, objective)
    require(len(cases) == 151, 'Expected 3 × 48 bank questions and seven controls')
    return cases


def lookup_arguments(case):
    return ['lookup', '--record', str(case['path']), '--question', case['question'],
            '--max-chars', str(case['budget'])]


def frame(lines):
    return '\n'.join([BEGIN, *lines, END, ''])


def read_display(stdout, case, arm):
    lines = stdout.splitlines()
    require(len(lines) >= 3 and lines[0] == BEGIN and lines[-1] == END and stdout.endswith('\n'),
            'Malformed stdout frame')
    require(len(stdout) <= case['budget'], 'Exceeded character budget')
    rows = [json.loads(line) for line in lines[1:-1]]
    items = {item['id']: item for item in case['items']}
    for row in rows:
        item = items[row.get('id', row.get('--item'))]
        require(item['status'] == row['status'], 'Changed status')
        if 'id' in row:
            require(row['recorded_quote'] == item['quote'] and row['scope'] == item.get('scope'),
                    'Quotation or scope differs from record')
        else:
            require(row == {'--item': item['id'], 'status': item['status']}, 'Wrong pointer contract')
    full = sum('recorded_quote' in row for row in rows)
    pointers = sum('--item' in row for row in rows)
    reviews = sum('review' in row for row in rows)
    condition = case['condition']
    require(all(isinstance(r['review'], str) and r['review'].strip() for r in rows if 'review' in r),
            'Expected a nonempty review')
    if condition == 'pointer':
        require(pointers == 1 and full == 0, 'Pointer test returned a different shape')
    elif condition == 'quoted':
        require(full == 1 and pointers == 0, 'Single quoted test returned a different shape')
    else:
        require(full >= 1 and pointers == 0, 'Expected fully quoted rows')
    if condition == 'trigger' and arm == 'candidate':
        require(reviews >= 1, 'Expected known visible warning')
    if arm == 'base':
        require(reviews == 0, 'Unexpected base warning')
    return rows, {'full': full, 'pointer': pointers, 'reviews': reviews, 'chars': len(stdout),
                  'bytes': len(stdout.encode('utf-8'))}


def load_entrypoints(cases, paths):
    modules = {arm: load(path, f'lookup_{arm}') for arm, path in paths.items()}
    handlers = {}
    outputs = []
    for key, case in sorted(cases.items()):
        display = {k: case[k] for k in ('case', 'condition', 'group', 'question', 'record_sha256', 'budget')}
        legacy = {}
        for arm, module in modules.items():
            args = argparse.Namespace(record=str(case['path']), question=case['question'], item=None,
                                      max_chars=case['budget'])
            items = case['items']
            rank, origins = module._lookup_rank(items, module._item_replacements(items), case['question'])
            render_args = (rank, origins, case['budget'])
            if arm == 'candidate':
                render_args += (case['question'],)
            lines = module._lookup_question_rows(*render_args)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = module.cmd_lookup(args)
            stdout = out.getvalue()
            require(code == 0 and err.getvalue() == '' and frame(lines) == stdout, f'Warmup failed: {key} {arm}')
            rows, shape = read_display(stdout, case, arm)
            legacy[arm] = [{k:v for k,v in r.items() if k != 'review'} for r in rows]
            display[arm] = {'stdout': stdout, 'stderr': '', 'rc': 0, **shape}
            handlers[key, arm] = (module.cmd_lookup, args, module._lookup_question_rows, render_args,
                                  lines, stdout)
        require(legacy['base'] == legacy['candidate'], f'Legacy output changed on {key}')
        outputs.append(display)
    return handlers, outputs


def schedule(cases):
    rng = random.Random(SEED)
    pairs = []

    def add(phase, condition, case, group, repeats, iterations):
        first_arms = list(ARMS) * (repeats // 2)
        rng.shuffle(first_arms)
        for repeat, first in enumerate(first_arms):
            pairs.append({'phase': phase, 'condition': condition, 'case': case, 'group': group,
                          'repeat': repeat, 'iterations': iterations, 'first': first})

    for (condition, case), row in sorted(cases.items()):
        for phase, repeats, iterations in [('cold_cli', 4, 1), ('warm_lookup', 8, 32), ('warm_renderer', 8, 96)]:
            add(phase, condition, case, row['group'], repeats, iterations)
    for i in range(24):
        block = f'init-{i:02d}'
        add('cold_init', 'init', block, block, 4, 1)
    rng.shuffle(pairs)
    return pairs


def child_cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round((r.ru_utime + r.ru_stime) * 1e9)


def child(argv, phase, expected, directory):
    start_utc_ns = time.time_ns()
    before_cpu = child_cpu()
    start = time.perf_counter_ns()
    proc = subprocess.run([sys.executable, '-B', *argv], cwd=directory, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    wall_ns = time.perf_counter_ns() - start
    cpu_ns = child_cpu() - before_cpu
    require(proc.returncode == 0 and not proc.stderr and proc.stdout == expected.encode(),
            f'{phase} {argv} returned {proc.returncode}: {proc.stderr!r} {proc.stdout!r}')
    return {'start_utc_ns': start_utc_ns, 'wall_ns': wall_ns, 'cpu_ns': cpu_ns}


def warm(phase, handlers, iterations):
    lookup, args, renderer, render_args, lines, stdout = handlers
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        start_utc_ns = time.time_ns()
        before_cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        if phase == 'warm_lookup':
            results = [lookup(args) for _ in range(iterations)]
        else:
            results = [renderer(*render_args) for _ in range(iterations)]
        wall_ns = time.perf_counter_ns() - start
        cpu_ns = time.process_time_ns() - before_cpu
    if phase == 'warm_lookup':
        require(results == [0] * iterations and out.getvalue() == stdout * iterations and not err.getvalue(),
                'Warm handler outputs changed')
    else:
        require(results == [lines] * iterations and not out.getvalue() and not err.getvalue(), 'Renderer changed')
    return {'start_utc_ns': start_utc_ns, 'wall_ns': wall_ns, 'cpu_ns': cpu_ns}


def timed_pair(row, cases, paths, handlers, directory):
    first = row['first']
    order = (first, next(arm for arm in ARMS if arm != first))
    phase = row['phase']
    key = row['condition'], row['case']
    result = dict(row)
    for arm in order:
        if phase == 'cold_init':
            result[arm] = child(['-c', INIT, str(paths[arm])], phase, '', directory)
        elif phase == 'cold_cli':
            result[arm] = child([str(paths[arm]), *lookup_arguments(cases[key])], phase,
                                handlers[key, arm][-1], directory)
        else:
            result[arm] = warm(phase, handlers[key, arm], row['iterations'])
    return result


def check_records(cases):
    for case in cases.values():
        require(digest(case['path'].read_bytes()) == case['record_sha256'], 'Staged record mutated')


def compressed(path, value):
    path.write_bytes(gzip.compress(b''.join(encode(r) + b'\n' for r in value), mtime=0))


def environment():
    return {'python': sys.executable, 'python_realpath': os.path.realpath(sys.executable),
            'version': sys.version, 'platform': platform.platform(), 'affinity': sorted(os.sched_getaffinity(0)),
            'hash_seed': os.environ['PYTHONHASHSEED'], 'pid': os.getpid(), 'load_average': os.getloadavg(),
            'cpu_count': os.cpu_count(), 'cpu_quota': (Path('/sys/fs/cgroup/cpu.max').read_text().strip()
                                                       if Path('/sys/fs/cgroup/cpu.max').exists() else None)}


def run(args):
    start = time.perf_counter()
    inputs = verify_inputs()
    out = args.out.resolve()
    out.mkdir(exist_ok=False, parents=True)
    stage = out / 'work'
    stage.mkdir()
    meta = {'started_utc': utc(), 'inputs': inputs, 'source_commits': PINS, 'source_sha256': SOURCES,
            'driver_sha256': digest(Path(__file__).read_bytes()), 'environment': environment(),
            'order_seed': SEED, 'mode': args.mode}
    write_json(out / 'start.json', meta)
    index = None
    try:
        paths = stage_sources(stage)
        cases = stage_cases(stage)
        handlers, outputs = load_entrypoints(cases, paths)
        compressed(out / 'displays.jsonl.gz', outputs)
        pairs = schedule(cases)
        meta['plan_sha256'] = digest(encode(pairs))
        meta['warmup_calls'] = {'handler': 302, 'renderer': 302}
        if args.mode == 'replay':
            evidence = args.evidence
            archived = (evidence / 'displays.jsonl.gz').read_bytes()
            require(gzip.decompress(archived) == gzip.decompress((out / 'displays.jsonl.gz').read_bytes()),
                    'Archived displays changed')
            expected_rows = [json.loads(l) for l in gzip.decompress((evidence / 'pairs.jsonl.gz').read_bytes()).splitlines()]
            require(len(expected_rows) == len(pairs), 'Archived pair count changed')
            for index, (actual, planned) in enumerate(zip(expected_rows, pairs)):
                require(all(actual[k] == v for k,v in planned.items()) and actual['index'] == index, 'Schedule changed')
                require(all(actual[arm][k] >= 0 for arm in ARMS for k in ('wall_ns', 'cpu_ns')), 'Invalid durations')
            wall_sum = 0
            for key, case in sorted(cases.items()):
                for arm in ARMS:
                    timing = child([str(paths[arm]), *lookup_arguments(case)], 'replay', handlers[key, arm][-1], stage)
                    wall_sum += timing['wall_ns']
            meta['verified_fresh_clis'] = len(cases) * len(ARMS)
            meta['verified_archived_pairs'] = len(pairs)
            meta['fresh_cli_wall_seconds'] = wall_sum / 1e9
        else:
            results = []
            record_file = out / 'progress.jsonl'
            meta['measurement_start_utc'] = utc()
            with record_file.open('x') as f:
                for index, planned in enumerate(pairs):
                    actual = timed_pair(planned, cases, paths, handlers, stage)
                    actual['index'] = index
                    print(encode(actual).decode(), file=f, flush=True)
                    results.append(actual)
            meta['measurement_end_utc'] = utc()
            compressed(out / 'pairs.jsonl.gz', results)
            meta['paired_batches_by_phase'] = Counter(r['phase'] for r in results)
        check_records(cases)
    except Exception as exc:
        write_json(out / 'failure.json', {'utc': utc(), 'index': index, 'error': repr(exc)})
        raise
    meta['ended_utc'] = utc()
    meta['elapsed_seconds'] = time.perf_counter() - start
    meta['load_average_end'] = os.getloadavg()
    meta['output_sha256'] = {p.name: digest(p.read_bytes()) for p in sorted(out.glob('*.gz'))}
    write_json(out / 'receipt.json', meta)
    print(json.dumps(meta, sort_keys=True))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode', choices=['measure', 'replay'])
    ap.add_argument('--out', required=True, type=Path, help='Fresh scratch directory')
    ap.add_argument('--evidence', type=Path, default=HERE / 'evidence')
    if os.environ.get('PYTHONHASHSEED') != '0' or not sys.dont_write_bytecode:
        ap.error('launch with PYTHONHASHSEED=0 python -B')
    run(ap.parse_args())
