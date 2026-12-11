"""Run the bounded closing verification of genuinely new dialogue-state cases."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import time
import unicodedata

HERE = Path(__file__).resolve().parent
ROOT = Path('/workspace/scratch/rumbo-eight-hour')
STATE = ROOT / 'continuous-state'
BRANCH = 'codex/intent-eight-hour-dec02'
PREFIX = 'experiments/intent-eight-hour/continuous-state'
EARLY_PATH = PREFIX + '/evidence/closing-replay-early.json'
ZERO = '0' * 64
NS = 10**9
VIEWS = ('current', 'preceding', 'recent', 'user_only', 'selected', 'wrong_preceding')


def utc(ns):
    return datetime.fromtimestamp(ns / NS, timezone.utc).isoformat(timespec='microseconds')


def scheduled(clock):
    return int(datetime.fromisoformat('2026-12-02T' + clock + '+00:00').timestamp()) * NS


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(content):
    return hashlib.sha256(content).hexdigest()


def need(test, explanation):
    if not test:
        raise ValueError(explanation)


def write(path, obj):
    pending = path.with_suffix('.pending')
    with pending.open('wb') as out:
        out.write(canon(obj) + b'\n')
        out.flush()
        os.fsync(out.fileno())
    os.replace(pending, path)


@contextmanager
def own(path):
    with path.open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def records(path):
    prior, n = ZERO, 0
    if not path.exists():
        return
    with path.open('rb') as src:
        for line in src:
            # The writer has one append syscall per receipt. An interrupted tail is not a receipt.
            if not line.endswith(b'\n'):
                break
            entry = json.loads(line)
            body = entry['event']
            need(entry['i'] == n and entry['chain'] == digest(bytes.fromhex(prior) + canon(body)), 'verification journal hash mismatch')
            yield entry
            prior, n = entry['chain'], n + 1


class Journal:
    def __init__(self, folder):
        self.path = folder / 'events.jsonl'
        self.i, self.last = 0, ZERO
        for e in records(self.path):
            self.i, self.last = e['i'] + 1, e['chain']
        if self.path.exists() and self.path.stat().st_size:
            with self.path.open('rb') as src:
                src.seek(-1, os.SEEK_END)
                need(src.read(1) == b'\n', 'torn final journal record needs inspection')
        self.fd = os.open(self.path, os.O_APPEND | os.O_WRONLY | os.O_CREAT, 0o600)

    def add(self, kind, **fields):
        event = {'kind': kind, 'utc_ns': time.time_ns(), **fields}
        tail = digest(bytes.fromhex(self.last) + canon(event))
        line = canon({'i': self.i, 'event': event, 'chain': tail}) + b'\n'
        need(os.write(self.fd, line) == len(line), 'short journal append')
        os.fsync(self.fd)
        self.i, self.last = self.i + 1, tail


def independent_score(answer, aliases):
    def tokenize(s):
        return re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', s).casefold())
    if not aliases:
        return not answer, float(not answer)
    pred = tokenize(answer)
    if not pred:
        return False, 0.0
    candidates = [tokenize(alias) for alias in aliases]
    a = Counter(pred)
    f1s = []
    for g in candidates:
        shared = sum(min(count, a[word]) for word, count in Counter(g).items())
        f1s.append((2 * shared) / (len(g) + len(pred)))
    return pred in candidates, max(f1s)


def matching(reference, actual):
    return (set(reference) == set(actual) and all(reference[k] == actual[k] for k in reference if k != 'margin')
            and math.isfinite(actual['margin']) and abs(actual['margin'] - reference['margin']) <= 1e-5)


def excluded(state, folder):
    skip = set()
    for path in sorted((HERE / 'evidence').glob('*replay*.json')):
        info = json.loads(path.read_bytes())
        skip.update(r['id'] for r in info.get('sampled', []))
        skip.update(r['id'] for r in info.get('cases', []))
    journals = {folder / 'events.jsonl', *(state / 'closing-replay').glob('dry-*/events.jsonl')}
    for path in journals:
        for entry in records(path):
            if entry['event']['kind'] == 'case_started':
                skip.add(entry['event']['id'])
    return skip


def snapshot(state, skip):
    path = state / 'state.sqlite'
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=3)
    try:
        db.execute('pragma query_only=ON')
        db.execute('begin')
        meta = json.loads(db.execute("select v from meta where k='progress'").fetchone()[0])
        owner = db.execute('select ended,reason from sessions where id=?', (meta['run'],)).fetchone()
        bins = defaultdict(list)
        prefix_chain, seen = ZERO, set()
        count = 0
        anchor = None
        checkpoints = []
        for path in (HERE / 'checkpoints').glob('*/manifest.json'):
            m = json.loads(path.read_bytes())
            receipt = state / 'observer/receipts' / (m['label'] + '.json')
            if receipt.exists() and m['stop_i_exclusive'] <= meta['completed_units']:
                checkpoints.append((m['stop_i_exclusive'], m['chain'], m['label'], json.loads(receipt.read_bytes())['commit']))
        if checkpoints:
            anchor = max(checkpoints)
        for i, uid, body, chain in db.execute('select i,id,body,chain from jobs order by i'):
            need(i == count and uid not in seen, 'duplicate or missing unit in replay prefix')
            seen.add(uid)
            need(digest(bytes.fromhex(prefix_chain) + body.encode()) == chain, 'source row hash mismatch')
            data = json.loads(body)
            need(uid == data['unit_id'], 'source row identifier changed')
            if uid not in skip:
                rank = digest(('closing-replay-v1|' + uid).encode())
                bins[(data['phase'], data['stratum'])].append((rank, i, uid, chain))
            prefix_chain, count = chain, count + 1
            if anchor and count == anchor[0]:
                need(chain == anchor[1], 'source prefix diverged from published checkpoint')
        need(prefix_chain == meta['chain'] and count == meta['completed_units'] and count > 0, 'worker high water disagrees with ledger')
        members = {key: iter(sorted(v)) for key, v in bins.items()}
        ranked = [case for round_ in itertools.zip_longest(*(members[k] for k in sorted(members))) for case in round_ if case]
        return ranked, {'units': count, 'chain': prefix_chain, 'source_last_utc': meta['last_utc'],
                        'worker_run': meta['run'], 'session_ended_utc': owner[0], 'session_end_reason': owner[1], 'anchor': anchor,
                        'eligible': len(ranked), 'excluded_in_prefix': count - len(ranked)}
    finally:
        db.close()


def reader(state, folder, end):
    from frame import Frame, canonical, sha
    from worker import infer, model, passage
    journal = Journal(folder)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL, max(.001, (end - time.time_ns()) / NS))
    try:
        total_start = time.perf_counter_ns()
        cpu_start = time.process_time_ns()
        journal.add('setup_started', pid=os.getpid())
        engine, tokenizer = model(state.parent / 'answerability/input')
        frame = Frame(state.parent / 'dialogue-confirmations/cache', 'test')
        frames = {'test': (frame, 0)}
        journal.add('setup_ready', monotonic_wall_ns=time.perf_counter_ns() - total_start,
                    process_cpu_ns=time.process_time_ns() - cpu_start, official_test_frame_units=len(frame.units))
        skipped = excluded(state, folder)
        ro = sqlite3.connect((state / 'state.sqlite').resolve().as_uri() + '?mode=ro', uri=True)
        ro.execute('pragma query_only=ON')
        while True:
            pin_start = time.perf_counter_ns()
            queue, prefix = snapshot(state, skipped)
            journal.add('verified_prefix', **prefix, monotonic_wall_ns=time.perf_counter_ns() - pin_start)
            for rank, i, uid, row_chain in queue:
                if time.time_ns() >= end - NS:
                    journal.add('stopped', reason='dispatch_deadline')
                    return
                if prefix['session_ended_utc'] is None and (state / 'stopped.json').exists():
                    closed = json.loads((state / 'stopped.json').read_bytes())
                    if closed.get('reason') == 'campaign_cutoff' and closed.get('run') == prefix['worker_run']:
                        break
                body, current_chain = ro.execute('select body,chain from jobs where i=? and id=?', (i, uid)).fetchone()
                need(current_chain == row_chain, 'selected row changed after verified snapshot')
                row = json.loads(body)
                phase, stratum = row['phase'], row['stratum']
                if phase not in frames:
                    need(phase == 'train', 'unexpected source phase')
                    frames[phase] = Frame(state.parent / 'dialogue-confirmations/cache', phase), len(frame.units)
                source_frame, offset = frames[phase]
                unit = source_frame.units[i - offset]
                previous, aliases = unit[-2:]
                carry = bool(set(previous) & set(aliases)) if previous and aliases else (not previous and not aliases)
                need((uid, row['dialogue'], stratum, row['settled'], row['carry_exact']) ==
                     (unit[0], unit[1], unit[5], bool(aliases), carry), 'registered source unit or comparator differs')
                question, views = source_frame.build(unit)
                need(set(views) == set(row['conditions']) == set(VIEWS), 'incomplete six-view source')
                skipped.add(uid)
                start_case = time.perf_counter_ns()
                journal.add('case_started', id=uid, index=i, rank=rank, stratum=stratum, phase=phase,
                            row_chain=row_chain, prefix_chain=prefix['chain'])
                for name in VIEWS:
                    context, drops = passage(question, views[name], tokenizer)
                    ref = row['conditions'][name]
                    expected = {key: ref[key] for key in ('input', 'dropped_turns', 'span', 'margin', 'answered', 'exact', 'f1')}
                    if time.time_ns() >= end - NS:
                        journal.add('stopped', reason='dispatch_deadline')
                        return
                    journal.add('dispatch', id=uid, view=name)
                    entered = time.time_ns()
                    if entered >= end - NS:
                        journal.add('skipped_dispatch', id=uid, view=name)
                        return
                    tick = time.perf_counter_ns()
                    prediction, (wall, cpu) = infer(engine, tokenizer, question, context)
                    finished = time.time_ns()
                    a, b = prediction['span_chars']
                    answer = context[a:b] if prediction['margin'] > 0 else ''
                    exact, f1 = independent_score(answer, aliases)
                    actual = {'input': sha(canonical([question, context])), 'dropped_turns': drops, 'span': [a, b],
                              'margin': prediction['margin'], 'answered': bool(answer), 'exact': exact, 'f1': f1}
                    journal.add('call', id=uid, view=name, start_utc_ns=entered, end_utc_ns=finished,
                                monotonic_work_ns=time.perf_counter_ns() - tick, model_wall_ns=round(wall * NS),
                                model_cpu_ns=round(cpu * NS), expected=expected, actual=actual, match=matching(expected, actual))
                journal.add('case_finished', id=uid, monotonic_work_ns=time.perf_counter_ns() - start_case)
            else:
                journal.add('stopped', reason='unique_eligible_cases_exhausted')
                return
    except Exception as exc:
        journal.add('failure', error=f'{type(exc).__name__}: {exc}')
        raise


def summarize(path):
    cases, issued, returned, cancelled = {}, set(), set(), set()
    metadata = {'setup': [], 'prefixes': [], 'reasons': [], 'failures': []}
    chain, count, work, wall, cpu = ZERO, 0, 0, 0, 0
    prior_end = first = last = last_start = last_dispatch = None
    gap_sum = max_gap = 0
    mismatches = []
    for record in records(path):
        count, chain = record['i'] + 1, record['chain']
        e = record['event']
        kind = e['kind']
        if kind in ('setup_started', 'setup_ready'):
            metadata['setup'].append(e)
        elif kind == 'verified_prefix':
            metadata['prefixes'].append(e)
        elif kind == 'case_started':
            need(e['id'] not in cases, 'repeated verification case')
            cases[e['id']] = {k: e[k] for k in ('id', 'index', 'rank', 'stratum', 'phase', 'row_chain', 'prefix_chain')}
            cases[e['id']].update(views=0, matches=0, finished=False)
        elif kind == 'dispatch':
            key = e['id'], e['view']
            need(key not in issued and key[0] in cases and key[1] in VIEWS, 'repeated or invalid model dispatch')
            issued.add(key)
            last_dispatch = e['utc_ns']
        elif kind == 'skipped_dispatch':
            cancelled.add((e['id'], e['view']))
        elif kind == 'call':
            key = e['id'], e['view']
            need(key in issued and key not in returned and key not in cancelled, 'model call lacks unique dispatch')
            need(matching(e['expected'], e['actual']) == e['match'], 'incorrect output comparison')
            returned.add(key)
            c = cases[key[0]]
            c['views'] += 1
            c['matches'] += int(e['match'])
            if not e['match']:
                mismatches.append({'id': key[0], 'view': key[1], 'expected': e['expected'], 'actual': e['actual']})
            first = e['start_utc_ns'] if first is None else first
            last_start, last = e['start_utc_ns'], e['end_utc_ns']
            if prior_end is not None:
                gap = max(0, e['start_utc_ns'] - prior_end)
                gap_sum += gap
                max_gap = max(gap, max_gap)
            prior_end = last
            work += e['monotonic_work_ns']
            wall += e['model_wall_ns']
            cpu += e['model_cpu_ns']
        elif kind == 'case_finished':
            c = cases[e['id']]
            need(c['views'] == 6 and not c['finished'], 'invalid six-view completion')
            c.update(finished=True, monotonic_work_ns=e['monotonic_work_ns'])
        elif kind == 'stopped':
            metadata['reasons'].append(e)
        elif kind == 'failure':
            metadata['failures'].append(e)
        else:
            raise ValueError('unknown journal event')
    complete = [case for case in cases.values() if case['finished'] and case['matches'] == 6]
    return {**metadata, 'journal_records': count, 'journal_head': chain, 'cases': list(cases.values()),
            'fully_matching_cases': len(complete), 'finished_six_view_cases': sum(c['finished'] for c in cases.values()),
            'fully_matching_by_stratum': dict(Counter(c['stratum'] for c in complete)), 'distinct_cases_started': len(cases),
            'completed_model_calls': len(returned), 'matching_model_calls': len(returned) - len(mismatches),
            'unresolved_dispatches': sorted(issued - returned - cancelled), 'cancelled_dispatches': len(cancelled),
            'mismatches': mismatches, 'model_wall_ns': wall, 'model_cpu_ns': cpu, 'call_work_ns': work,
            'intercall_gap_ns': gap_sum, 'max_intercall_gap_ns': max_gap,
            'latest_dispatch_utc': utc(last_dispatch) if last_dispatch else None,
            'last_completed_call_start_utc': utc(last_start) if last_start else None,
            'first_completed_call_start_utc': utc(first) if first else None, 'last_completed_call_end_utc': utc(last) if last else None}


def early_publication(repo, lock_path, folder, deadline):
    """Optional remote-only commit with an isolated index and a bounded shared lock."""
    result = {'observed_utc': utc(time.time_ns()), 'status': 'skipped'}
    try:
        data = summarize(folder / 'events.jsonl')
        need(data['fully_matching_cases'] > 0 and not data['failures'], 'no verified tranche yet')
        tranche = {'captured_utc': utc(time.time_ns()), 'scope': 'Closing replay through this journal head', **data}
        raw = canon(tranche) + b'\n'
        env = {**os.environ, 'GIT_INDEX_FILE': str((folder / 'early.index').resolve())}
        def git(*args, content=None, shared=False):
            remaining = (deadline - time.time_ns()) / NS
            need(remaining > 1.5, 'optional publication cutoff')
            p = subprocess.run(['git', '-C', str(repo), *args], input=content, capture_output=True,
                               env=os.environ if shared else env, check=True, timeout=min(7, remaining - 1))
            return p.stdout.strip().decode()
        with own(lock_path):
            need(time.time_ns() < deadline - 12 * NS, 'insufficient optional publication time')
            need(git('branch', '--show-current') == BRANCH, 'wrong branch')
            git('fetch', '--quiet', '--no-tags', 'origin', BRANCH)
            base = git('rev-parse', 'FETCH_HEAD')
            need(git('rev-parse', 'HEAD') == base, 'shared worktree has pending changes in history')
            need(not git('ls-tree', base, '--', EARLY_PATH), 'an early tranche is already present')
            git('read-tree', base)
            blob = git('hash-object', '-w', '--stdin', content=raw)
            git('update-index', '--add', '--cacheinfo', f'100644,{blob},{EARLY_PATH}')
            tree = git('write-tree')
            head = git('commit-tree', tree, '-p', base, '-m', 'Publish observed closing model-replay tranche')
            need(time.time_ns() < deadline - 6 * NS, 'insufficient push and readback time')
            git('push', '--quiet', 'origin', head + ':refs/heads/' + BRANCH)
            result.update(status='pushed', commit=head, path=EARLY_PATH)
            git('fetch', '--quiet', '--no-tags', 'origin', BRANCH)
            remote = git('rev-parse', 'FETCH_HEAD')
            need(git('merge-base', head, remote) == head and git('rev-parse', f'{remote}:{EARLY_PATH}') == blob,
                 'optional tranche readback failed')
            result.update(status='remote_verified', remote_head=remote, journal_head=data['journal_head'])
            # The source worktree has no prewritten tranche file. A normal fast-forward installs it.
            git('merge', '--ff-only', '--quiet', remote, shared=True)
    except Exception as error:
        result['detail'] = f'{type(error).__name__}: {error}'
    result['finished_utc'] = utc(time.time_ns())
    write(folder / 'early-publication.json', result)


def wait_until(at):
    while time.time_ns() < at:
        time.sleep(min(30, max(.001, (at - time.time_ns()) / NS)))


def reader_lock_available(folder):
    try:
        with own(folder / 'reader.lock'):
            return True
    except BlockingIOError:
        return False


def command(child, state, folder, end):
    return [sys.executable, '-B', str(Path(__file__).resolve()), child, '--state', str(state),
            '--out', str(folder), '--end-ns', str(end)]


def supervise(state, folder, start, end, production):
    folder.mkdir(parents=True, exist_ok=True)
    with own(folder / 'owner.lock'):
        receipt = folder / 'receipt.json'
        if receipt.exists():
            stored = json.loads(receipt.read_bytes())
            verified = summarize(folder / 'events.jsonl')
            need(all(stored.get(k) == v for k, v in verified.items()), 'existing final receipt differs from journal')
            return stored
        config = {'supervisor_pid': os.getpid(), 'armed_utc': utc(time.time_ns()), 'planned_start_utc': utc(start),
                  'inference_cutoff_utc': utc(end), 'mode': 'closing' if production else 'dry-run',
                  'observer_source_sha256': digest(Path(__file__).read_bytes())}
        write(folder / 'armed.json', config)
        wait_until(start)
        actual_start = time.time_ns()
        model = early = None
        retry_after = 0
        launches = []
        early_attempt = False
        finished = False
        last_progress = 0
        env = {**os.environ, 'PYTHONPATH': os.pathsep.join(filter(None, (str(state.parent / 'external/deps'), os.getenv('PYTHONPATH'))))}
        log = (folder / 'supervisor.log').open('ab')
        try:
            while time.time_ns() < end and not finished:
                now = time.time_ns()
                if model is None and now >= retry_after and now < end - NS and reader_lock_available(folder):
                    model = subprocess.Popen(command('_reader', state, folder, end), stdin=subprocess.DEVNULL, stdout=log,
                                             stderr=subprocess.STDOUT, start_new_session=True, env=env)
                    launches.append({'pid': model.pid, 'started_utc': utc(time.time_ns())})
                if model is not None and model.poll() is not None:
                    launches[-1]['exit'] = model.returncode
                    launches[-1]['exit_observed_utc'] = utc(time.time_ns())
                    finished = model.returncode == 0 or time.time_ns() >= end - NS
                    if not finished:
                        # A failed reproducibility check is evidence. Do not churn the same failing input.
                        recorded = summarize(folder / 'events.jsonl')
                        finished = bool(recorded['failures']) or len(launches) >= 3
                    model = None
                    retry_after = time.time_ns() + NS // 4
                if production and not early_attempt and now >= scheduled('17:49:12'):
                    early_attempt = True
                    if now < scheduled('17:49:24'):
                        early = subprocess.Popen(command('_early', state, folder, scheduled('17:49:38')),
                                                 stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                                 start_new_session=True, env=env)
                if early is not None and early.poll() is None and now >= scheduled('17:49:38'):
                    os.killpg(early.pid, signal.SIGKILL)
                if now - last_progress >= 2 * NS and now < end - 2 * NS:
                    progress = summarize(folder / 'events.jsonl')
                    write(folder / 'progress.json', {'observed_utc': utc(time.time_ns()), **progress})
                    last_progress = now
                time.sleep(min(.10, max(.001, (end - time.time_ns()) / NS)))
        finally:
            for child in (model, early):
                if child is not None and child.poll() is None:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    child.wait(timeout=1.5)
            if model is not None and launches and 'exit' not in launches[-1]:
                launches[-1].update(exit=model.returncode, exit_observed_utc=utc(time.time_ns()))
            log.close()
            validation_error = None
            try:
                result = summarize(folder / 'events.jsonl')
            except Exception as exc:
                validation_error = f'{type(exc).__name__}: {exc}'
                result = {'journal_validation_error': validation_error}
            early_file = folder / 'early-publication.json'
            final = {**config, 'actual_supervisor_start_utc': utc(actual_start), 'reader_processes': launches,
                     'early_branch_publication': json.loads(early_file.read_bytes()) if early_file.exists() else None,
                     'journal_file': 'events.jsonl', 'finalized_utc': utc(time.time_ns()), **result}
            if validation_error:
                final['status'] = 'journal_validation_failed'
            elif result['failures'] or result['mismatches']:
                final['status'] = 'verification_failures_observed'
            elif result['fully_matching_cases'] and result['reasons']:
                final['status'] = 'verified_tranche'
            elif result['fully_matching_cases']:
                final['status'] = 'verified_tranche_at_hard_stop'
            else:
                final['status'] = 'no_completed_verified_cases'
            write(receipt, final)
        return final


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['arm', 'dry-run', 'audit', '_reader', '_early'])
    p.add_argument('--state', type=Path, default=STATE)
    p.add_argument('--out', type=Path)
    p.add_argument('--seconds', type=float, default=24)
    p.add_argument('--end-ns', type=int)
    args = p.parse_args()
    state = args.state.resolve()
    base = state / 'closing-replay'
    if args.command == 'arm':
        need(args.out is None, 'production uses a single fixed owner directory')
        result = supervise(state, base, scheduled('17:48:25'), scheduled('17:53:34'), True)
    elif args.command == 'dry-run':
        need(5 <= args.seconds <= 120 and args.out is None, 'dry run takes 5 to 120 seconds and uses an isolated directory')
        now = time.time_ns()
        result = supervise(state, base / ('dry-' + str(now)), now, now + int(args.seconds * NS), False)
    elif args.command == 'audit':
        folder = (args.out or base).resolve()
        saved = json.loads((folder / 'receipt.json').read_bytes())
        result = summarize(folder / 'events.jsonl')
        need(all(saved[k] == v for k, v in result.items()), 'receipt differs from recomputed raw evidence')
    elif args.command == '_reader':
        with own(args.out.resolve() / 'reader.lock'):
            reader(state, args.out.resolve(), args.end_ns)
        return
    else:
        early_publication(HERE.parents[2], state.parent / 'publish.lock', args.out.resolve(), args.end_ns)
        return
    print(json.dumps({k: result.get(k) for k in ('status', 'journal_head', 'fully_matching_cases', 'completed_model_calls',
                                                'matching_model_calls', 'model_wall_ns', 'model_cpu_ns', 'finalized_utc')}, indent=2))


if __name__ == '__main__':
    main()
