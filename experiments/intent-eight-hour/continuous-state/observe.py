"""Observe, recover, and publish committed units from the continuous SGD study."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

BRANCH = 'codex/intent-eight-hour-dec02'
PREFIX = Path('experiments/intent-eight-hour/continuous-state')
VIEWS = ('current', 'preceding', 'recent', 'user_only', 'selected', 'wrong_preceding')
ZERO = '0' * 64
NS = 10**9
DATE = '2026-12-02'
DEPS = Path('/workspace/scratch/rumbo-eight-hour/external/deps')


def instant(clock):
    return datetime.fromisoformat(f'{DATE}T{clock}+00:00').timestamp()


def iso(t=None):
    return datetime.fromtimestamp(time.time() if t is None else t, timezone.utc).isoformat(timespec='microseconds')


def unix_ns(stamp):
    # The worker may supply more digits than datetime's microsecond resolution.
    match = re.fullmatch(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(?:Z|\+00:00)', stamp)
    if not match:
        raise ValueError(f'invalid UTC timestamp {stamp!r}')
    return int(datetime.fromisoformat(match[1] + '+00:00').timestamp()) * NS + int((match[2] or '').ljust(9, '0'))


def check(test, message):
    if not test:
        raise ValueError(message)


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.pending')
    with tmp.open('wb') as out:
        out.write(encoded(data))
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, path)


def filehash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for buffer in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(buffer)
    return digest.hexdigest()


@contextmanager
def lock(path, wait=False):
    with path.open('a+b') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        yield


def locked(path):
    try:
        with lock(path):
            return False
    except BlockingIOError:
        return True


def connect(state):
    return sqlite3.connect((state / 'state.sqlite').as_uri() + '?mode=ro', uri=True, timeout=8)


def empty():
    return {'completed_units': 0, 'chain': ZERO, 'active_start_utc': None, 'last_utc': None,
            'working_wall_ns': 0, 'real_calls': 0, 'inference_wall_ns': 0, 'inference_cpu_ns': 0,
            'between_units_ns': 0, 'max_between_units_ns': 0, 'backward_clock_ns': 0,
            'sum_unit_utc_minus_work_ns': 0, 'last_run': None, 'worker_changes': [],
            'phase_counts': {}, 'stratum_counts': {}, 'conditions': {}, 'phase_stratum_conditions': {},
            'paired_exact': {}, 'carry_forward': {}}


def observe_unit(summary, row):
    i, uid, body, chain = row
    check(i == summary['completed_units'], 'noncontiguous unit index')
    actual = hashlib.sha256(bytes.fromhex(summary['chain']) + body.encode('utf-8')).hexdigest()
    check(actual == chain, f'chain mismatch at {i}')
    item = json.loads(body)
    check(uid == item['unit_id'], f'unit ID mismatch at {i}')
    check(all(isinstance(item[k], str) for k in ('phase', 'stratum', 'dialogue')), 'invalid grouping key')
    cond = item['conditions']
    check(set(cond) == set(VIEWS), f'incomplete matched unit at {i}')
    work = item['work_ns']
    check(type(work) is int and work >= 0, 'invalid monotonic unit duration')
    start, stop = unix_ns(item['start_utc']), unix_ns(item['end_utc'])
    if i == 0:
        summary['active_start_utc'] = item['start_utc']
    else:
        gap = start - unix_ns(summary['last_utc'])
        summary['between_units_ns'] += max(gap, 0)
        summary['backward_clock_ns'] += max(-gap, 0)
        summary['max_between_units_ns'] = max(summary['max_between_units_ns'], gap)
        if item['run'] != summary['last_run']:
            summary['worker_changes'].append({'first_new_i': i, 'last_end_utc': summary['last_utc'],
                                              'next_start_utc': item['start_utc'], 'elapsed_ns': gap})
    summary['sum_unit_utc_minus_work_ns'] += stop - start - work
    summary['last_run'] = item['run']
    summary['last_utc'] = item['end_utc']
    summary['working_wall_ns'] += work
    summary['completed_units'] += 1
    summary['chain'] = chain
    for k in ('phase', 'stratum'):
        counts = summary[k + '_counts']
        counts[item[k]] = counts.get(item[k], 0) + 1
    if 'carry_exact' in item:
        check(type(item['carry_exact']) is bool and type(item['settled']) is bool, 'invalid carry-forward flags')
        base = summary['carry_forward'].setdefault(item['phase'], {}).setdefault(item['stratum'], {'units': 0, 'exact': 0, 'settled': 0})
        base['units'] += 1
        base['exact'] += item['carry_exact']
        base['settled'] += item['settled']
    group = summary['phase_stratum_conditions'].setdefault(item['phase'], {}).setdefault(item['stratum'], {})
    for view in VIEWS:
        c = cond[view]
        check(type(c['exact']) is bool and type(c['answered']) is bool, 'invalid exact or answered flag')
        check(type(c['num_calls']) is int and c['num_calls'] in (0, 1), 'invalid call count')
        check(type(c['f1']) in (float, int) and math.isfinite(c['f1']) and 0 <= c['f1'] <= 1, 'invalid F1')
        check(all(type(c[k]) is int and c[k] >= 0 for k in ('wall_ns', 'cpu_ns')), 'invalid condition duration')
        check(c['num_calls'] or c['wall_ns'] == c['cpu_ns'] == 0, 'cached input has inference time')
        summary['real_calls'] += c['num_calls']
        summary['inference_wall_ns'] += c['wall_ns']
        summary['inference_cpu_ns'] += c['cpu_ns']
        for table in (summary['conditions'], group):
            s = table.setdefault(view, {'units': 0, 'exact': 0, 'answered': 0, 'f1_sum': 0.0,
                                        'real_calls': 0, 'wall_ns': 0, 'cpu_ns': 0, 'outcomes': {}})
            s['units'] += 1
            s['exact'] += c['exact']
            s['answered'] += c['answered']
            s['f1_sum'] += c['f1']
            s['real_calls'] += c['num_calls']
            s['wall_ns'] += c['wall_ns']
            s['cpu_ns'] += c['cpu_ns']
            outcome = ('answered' if c['answered'] else 'abstained') + ('_exact' if c['exact'] else '_inexact')
            s['outcomes'][outcome] = s['outcomes'].get(outcome, 0) + 1
    for left, right in itertools.combinations(VIEWS, 2):
        pair = summary['paired_exact'].setdefault(left + '/' + right, [0, 0, 0, 0])
        pair[2 * cond[left]['exact'] + cond[right]['exact']] += 1


def final_report(summary):
    n = summary['completed_units']
    span = (unix_ns(summary['last_utc']) - unix_ns(summary['active_start_utc'])) / NS
    selected = summary['conditions']['selected']['outcomes']
    first = f"The committed prefix contains **{n:,} matched cases**, {6*n:,} view evaluations and **{summary['real_calls']:,} fresh model calls**. From {summary['active_start_utc']} to {summary['last_utc']}, the observed span was {span:,.3f} seconds. Monotonic work inside committed units totaled {summary['working_wall_ns']/NS:,.3f} seconds, including {summary['inference_wall_ns']/NS:,.3f} seconds inside inference. Model process CPU totaled {summary['inference_cpu_ns']/NS:,.3f} seconds."
    second = f"The slot-selected history produced {selected.get('answered_exact',0):,} exact answers, {selected.get('abstained_exact',0):,} correct reviews and {selected.get('abstained_inexact',0):,} reviews on settled values. Across all cases, positive gaps between units totaled {summary['between_units_ns']/NS:,.3f} seconds, the longest gap was {summary['max_between_units_ns']/NS:,.3f} seconds and the receipt chain recorded {len(summary['worker_changes']):,} worker identity changes."
    lines = ['# Continuous dialogue-state measurements at close', '', first, '', second, '',
             '| Evidence shown | Correct answer | Correct review | Unsupported answer on absent state | Wrong answer on settled state | Review on settled state | Mean token F1 |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for view in VIEWS:
        c = summary['conditions'][view]
        o = c['outcomes']
        unsupported = sum(k[view]['outcomes'].get('answered_inexact', 0) for groups in summary['phase_stratum_conditions'].values()
                          for name, k in groups.items() if name in ('absent', 'cleared'))
        cells = [o.get('answered_exact', 0), o.get('abstained_exact', 0), unsupported,
                 o.get('answered_inexact', 0) - unsupported, o.get('abstained_inexact', 0)]
        check(sum(cells) == n, 'report outcome denominator does not match the verified prefix')
        lines.append('| ' + ' | '.join([view, *(f'{v:,}' for v in cells), f"{c['f1_sum']/n:.4f}"]) + ' |')
    lines.extend(['', 'The order interleaves state-change strata from a public simulator. Adjacent turns in a dialogue are dependent. Exact agreement uses accepted normalized strings and can miss paraphrases. An unsupported answer assigns a concrete value when the slot is absent or cleared. A review means the reader abstained. The timing includes completed units only. The closing fresh-model replay has a separate receipt.', '',
                  '[Cumulative scores and per-stratum counts](summary.json) · [Checkpoint manifest](manifest.json) · [Closing verification procedure](../../CLOSING_REPLAY.md)', ''])
    return ('\n'.join(lines)).encode()


def audit_archive(folder, previous):
    manifest = read(folder / 'manifest.json')
    archive = folder / 'rows.jsonl.gz'
    check(manifest['row_file_sha256'] == filehash(archive), 'compressed rows hash mismatch')
    check(manifest['summary_sha256'] == filehash(folder / 'summary.json'), 'summary hash mismatch')
    check(manifest['first_i'] == previous['completed_units'] and manifest['previous_chain'] == previous['chain'],
          'disjoint increment does not start at the preceding chain head')
    with gzip.open(archive, 'rt', encoding='utf-8') as rows:
        for line in rows:
            r = json.loads(line)
            observe_unit(previous, (r['i'], r['id'], r['body'], r['chain']))
    check(manifest['stop_i_exclusive'] == previous['completed_units'] and manifest['chain'] == previous['chain'],
          'disjoint increment does not end at the advertised head')
    check(previous == read(folder / 'summary.json'), 'cumulative scores or timings disagree with archive')
    if 'report_sha256' in manifest:
        check(filehash(folder / 'REPORT.md') == manifest['report_sha256'] and
              (folder / 'REPORT.md').read_bytes() == final_report(previous), 'final report differs from verified scores')
    return previous


def directories(output):
    paths = [p.parent for p in output.glob('*/manifest.json')]
    return sorted(paths, key=lambda p: (read(p / 'manifest.json')['first_i'], read(p / 'manifest.json')['captured_utc']))


def verify(output):
    summary = empty()
    dirs = directories(output)
    previous_name = None
    for d in dirs:
        m = read(d / 'manifest.json')
        check(m['label'] == d.name and m['previous_checkpoint'] == previous_name, 'checkpoint lineage mismatch')
        audit_archive(d, summary)
        previous_name = d.name
    return {k: summary[k] for k in ('completed_units', 'real_calls', 'chain')} | {'verified_increments': len(dirs)}


def main_count(state):
    if not (state / 'state.sqlite').exists():
        return 0
    try:
        with connect(state) as db:
            i = db.execute('SELECT MAX(i) FROM jobs').fetchone()[0]
        return 0 if i is None else i + 1
    except sqlite3.OperationalError as exc:
        if 'no such table' in str(exc):
            return 0
        raise


class Observer:
    def __init__(self, repo, state):
        self.repo, self.state = repo, state
        self.source = repo / PREFIX
        self.controls = state / 'observer'
        self.controls.mkdir(parents=True, exist_ok=True)
        self.output = self.source / 'checkpoints'

    def event(self, event, **details):
        with (self.controls / 'events.jsonl').open('ab') as out:
            out.write(encoded({'utc': iso(), 'event': event, **details}))
            out.flush()
            os.fsync(out.fileno())

    def health(self):
        if locked(self.state / 'worker.lock'):
            return 'worker lock held'
        if time.time() >= instant('17:48:45'):
            return 'worker period closed'
        stopped = self.state / 'stopped.json'
        if stopped.exists() and read(stopped).get('reason') == 'queue_exhausted':
            return 'registered work queue exhausted'
        if time.time() < instant('12:20:00') and not main_count(self.state):
            return 'initial setup grace'
        source = self.source / 'worker.py'
        check(source.is_file(), 'worker source is not available')
        before_n = main_count(self.state)
        last_commit = None
        if before_n:
            with connect(self.state) as db:
                last_commit = json.loads(db.execute('SELECT body FROM jobs WHERE i=?', (before_n - 1,)).fetchone()[0])['end_utc']
        marker = self.controls / 'last-recovery.json'
        if marker.exists() and time.time() - read(marker)['epoch'] < 20:
            return 'waiting for replacement to acquire worker lock'
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join(str(x) for x in (DEPS, env.get('PYTHONPATH')) if x)
        with (self.controls / 'worker-recovery.log').open('ab') as log:
            child = subprocess.Popen([sys.executable, '-B', str(source), 'run', '--state', str(self.state)],
                                     cwd=self.source, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                     env=env, start_new_session=True)
        event = {'pid': child.pid, 'epoch': time.time(), 'previous_units': before_n, 'last_commit_utc': last_commit}
        write(marker, event)
        self.event('worker_recovery_started', **event)
        return 'recovery started'

    def capture(self, label):
        check(label == 'launch' or re.fullmatch(r'\d{4}', label), 'unexpected checkpoint label')
        out = self.output / label
        if (out / 'manifest.json').exists():
            return out
        self.output.mkdir(parents=True, exist_ok=True)
        dirs = directories(self.output)
        previous = dirs[-1] if dirs else None
        before = read(previous / 'summary.json') if previous else empty()
        begin, prev_chain = before['completed_units'], before['chain']
        self.controls.mkdir(exist_ok=True, parents=True)
        captured = iso()
        with tempfile.TemporaryDirectory(dir=self.controls, prefix='build-') as tmp:
            folder = Path(tmp) / label
            folder.mkdir()
            with connect(self.state) as db, (folder / 'rows.jsonl.gz').open('wb') as raw:
                db.execute('BEGIN')
                stop = db.execute('SELECT MAX(i) FROM jobs').fetchone()[0]
                check(stop is not None and stop + 1 >= begin, 'worker database precedes archived prefix')
                check(stop + 1 > begin or label == '1749', 'no new completed units')
                if begin:
                    check(db.execute('SELECT chain FROM jobs WHERE i=?', (begin - 1,)).fetchone()[0] == prev_chain,
                          'worker database does not extend previous remote prefix')
                with gzip.GzipFile(filename='', mode='wb', compresslevel=5, mtime=0, fileobj=raw) as archive:
                    rows = db.execute('SELECT i,id,body,chain FROM jobs WHERE i>=? AND i<=? ORDER BY i', (begin, stop))
                    for row in rows:
                        observe_unit(before, row)
                        archive.write(encoded(dict(zip(('i', 'id', 'body', 'chain'), row))))
                check(before['completed_units'] == stop + 1, 'database ends before claimed high water')
            write(folder / 'summary.json', before)
            events = self.controls / 'events.jsonl'
            recoveries = [e for e in (json.loads(line) for line in events.read_bytes().splitlines())
                          if e['event'] == 'worker_recovery_started'] if events.exists() else []
            progress = self.state / 'progress.json'
            witness = read(progress) if progress.is_file() else {}
            keys = ('completed_units', 'real_calls', 'working_wall_ns', 'inference_wall_ns', 'inference_cpu_ns',
                    'active_start_utc', 'last_utc', 'chain')
            progress_observed = {k: witness[k] for k in keys if k in witness}
            if progress_observed.get('completed_units') == before['completed_units']:
                check(all(before[k] == v for k, v in progress_observed.items()), 'matching worker progress disagrees')
            manifest = {'label': label, 'captured_utc': captured, 'first_i': begin, 'stop_i_exclusive': stop + 1,
                        'previous_chain': prev_chain, 'chain': before['chain'], 'previous_checkpoint': previous.name if previous else None,
                        'row_file_sha256': filehash(folder / 'rows.jsonl.gz'), 'summary_sha256': filehash(folder / 'summary.json'),
                        'worker_progress_as_observed_after_export': progress_observed, 'observer_recoveries_so_far': recoveries}
            frames = [read(path) for path in sorted(self.state.glob('frame-*.json'))]
            manifest['worker_lock_held_after_export'] = locked(self.state / 'worker.lock')
            manifest['queues_as_observed'] = [{**frame, 'remaining_at_archived_prefix': frame['size'] - before['phase_counts'].get(frame['phase'], 0)} for frame in frames]
            if label == '1749':
                (folder / 'REPORT.md').write_bytes(final_report(before))
                manifest['report_sha256'] = filehash(folder / 'REPORT.md')
            write(folder / 'manifest.json', manifest)
            audit_archive(folder, read(previous / 'summary.json') if previous else empty())
            os.rename(folder, out)
        self.event('verified_increment', label=label, first_i=begin, stop_i_exclusive=stop + 1, head=before['chain'])
        return out

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), *map(str, args)], check=True,
                              capture_output=True, text=True, timeout=45).stdout.strip()

    def publish(self, label, paths):
        receipt = self.controls / 'receipts' / (label + '.json')
        paths = [p.relative_to(self.repo).as_posix() for p in paths]
        with lock(self.state.parent / 'publish.lock', wait=True):
            check(self.git('branch', '--show-current') == BRANCH, 'checkout branch changed')
            self.git('fetch', '--quiet', '--no-tags', 'origin', BRANCH)
            remote = self.git('rev-parse', 'FETCH_HEAD')
            head = self.git('rev-parse', 'HEAD')
            if head != remote:
                if self.git('merge-base', head, remote) == head:
                    self.git('merge', '--ff-only', '--quiet', remote)
                else:
                    # A retry may own the only pending commit. Never publish another lane's local work.
                    check(self.git('rev-parse', head + '^') == remote and
                          self.git('show', '-s', '--format=%s', head) == f'Publish continuous-state {label}' and
                          set(self.git('diff', '--name-only', remote, head).splitlines()) <= set(paths),
                          'remote and checkout await reconciliation by the owning publisher')
            if label != 'observer-registration':
                remote_checkpoints = set(self.git('ls-tree', '-r', '--name-only', remote, '--', PREFIX / 'checkpoints').splitlines())
                changed = set(self.git('diff', '--name-only', remote, '--', PREFIX / 'checkpoints').splitlines())
                check(not (remote_checkpoints & changed), 'an immutable remote checkpoint differs from local files')
                existing = remote_checkpoints.intersection(paths)
                check(not existing or existing == set(paths), 'partial remote checkpoint exists')
                for path in existing:
                    check(self.git('hash-object', '--', path) == self.git('rev-parse', f'{remote}:{path}'),
                          'an immutable remote checkpoint differs from local files')
            # Immutable ordinary files only; all housekeeping and credentials stay out of the branch.
            for path in paths:
                check((self.repo / path).is_file() and not (self.repo / path).is_symlink(), 'invalid publish path')
            self.git('add', '--', *paths)
            if self.git('diff', '--cached', '--name-only', '--', *paths):
                self.git('commit', '--only', '--quiet', '-m', f'Publish continuous-state {label}', '--', *paths)
            head = self.git('rev-parse', 'HEAD')
            check(all(self.git('rev-parse', f'{head}:{p}') == self.git('hash-object', '--', p) for p in paths),
                  'local immutable artifact hashes disagree with committed blobs')
            self.git('push', '--quiet', 'origin', head + ':refs/heads/' + BRANCH)
            self.git('fetch', '--quiet', '--no-tags', 'origin', BRANCH)
            remote = self.git('rev-parse', 'FETCH_HEAD')
            check(self.git('merge-base', head, remote) == head, 'published commit missing on remote branch')
            check(all(self.git('rev-parse', f'{remote}:{p}') == self.git('rev-parse', f'{head}:{p}') for p in paths),
                  'remote branch artifacts disagree with verified commit')
            result = {'label': label, 'commit': head, 'remote_head': remote, 'verified_utc': iso(), 'paths': paths}
            write(receipt, result)
        self.event('verified_remote', label=label, commit=head)
        return result

    def checkpoint(self, label):
        existed = (self.output / label / 'manifest.json').exists()
        folder = self.capture(label)
        if existed:
            verify(self.output)
        files = ['rows.jsonl.gz', 'summary.json', 'manifest.json']
        if label == '1749':
            files.append('REPORT.md')
        return self.publish(label, [folder / name for name in files])

    def run(self):
        self.event('observer_armed', pid=os.getpid(), worker_cutoff_utc=iso(instant('17:48:45')),
                   final_publication_utc=iso(instant('17:49:00')))
        schedule = [(f'{h:02}{m:02}', instant(f'{h:02}:{m-1:02}:25')) for h in range(12, 18) for m in (18, 48)]
        deadline = instant('17:50:10')
        last_health, last_status = 0., 0.
        while time.time() < deadline:
            now = time.time()
            try:
                if now - last_health >= 6:
                    self.health()
                    last_health = now
                count = main_count(self.state)
                if now - last_status >= 10:
                    write(self.controls / 'status.json', {'observed_utc': iso(), 'pid': os.getpid(), 'completed_units': count,
                          'worker_lock_held': locked(self.state / 'worker.lock')})
                    last_status = now
                # Repair prepared local increments before moving the cumulative frontier.
                for folder in directories(self.output):
                    if not (self.controls / 'receipts' / (folder.name + '.json')).is_file():
                        self.checkpoint(folder.name)
                if count >= 40 and not (self.output / 'launch' / 'manifest.json').exists():
                    self.checkpoint('launch')
                elif count and now >= instant('17:49:00') and (not locked(self.state / 'worker.lock') or now >= instant('17:49:20')):
                    self.checkpoint('1749')
                    self.event('final_remote_complete', worker_lock_held=locked(self.state / 'worker.lock'))
                    return
                elif (self.output / 'launch' / 'manifest.json').exists():
                    latest = directories(self.output)[-1]
                    manifest = read(latest / 'manifest.json')
                    cutoff = unix_ns(manifest['captured_utc']) / NS
                    due = [(label, fire) for label, fire in schedule if cutoff < fire <= now]
                    if due and count > manifest['stop_i_exclusive']:
                        self.checkpoint(due[-1][0])
                time.sleep(2)
            except Exception as exc:
                self.event('retry', reason=repr(exc))
                time.sleep(3)
        raise RuntimeError('observation window closed before final receipt')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[3])
    ap.add_argument('--state', type=Path, default=Path('/workspace/scratch/rumbo-eight-hour/continuous-state'))
    cmds = ap.add_subparsers(dest='action', required=True)
    for name in ('run', 'registration', 'verify', 'health'):
        cmds.add_parser(name)
    cmds.add_parser('checkpoint').add_argument('label')
    args = ap.parse_args()
    if args.action == 'verify':
        result = verify(args.repo.resolve() / PREFIX / 'checkpoints')
    else:
        obs = Observer(args.repo.resolve(), args.state.resolve())
        with lock(obs.controls / 'observer.lock'):
            if args.action == 'registration':
                result = obs.publish('observer-registration', [obs.source / 'observe.py', obs.source / 'OPERATIONS.md'])
            elif args.action == 'health':
                result = obs.health()
            elif args.action == 'checkpoint':
                result = obs.checkpoint(args.label)
            else:
                result = obs.run()
    if result is not None:
        print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
