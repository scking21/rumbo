"""Archive the user-directed early stop of the frozen twenty-lane campaign."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from cutoff_timing import validate as validate_timing

HERE = Path(__file__).resolve().parent
SOURCE = 'da0c66b88f6f742168fcf6a9705ef65639dd273d'
DEFAULT_LAB = HERE.parent if (HERE.parent / 'audit.py').is_file() else HERE / 'frozen/experiments/intent-twenty'
WORK_DEADLINE = datetime.fromisoformat('2026-12-01T21:59:45+00:00')
CUTOFF = datetime.fromisoformat('2026-12-01T22:00:00+00:00')


def require(condition, issue):
    if not condition:
        raise ValueError(issue)


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def now():
    return datetime.now(timezone.utc)


def utc(value):
    result = datetime.fromisoformat(value)
    require(result.utcoffset() is not None, f'Missing timezone in {value!r}')
    return result.astimezone(timezone.utc)


@contextmanager
def hard_deadline(when):
    remaining = (when - now()).total_seconds()
    if remaining <= 1:
        raise TimeoutError('The campaign packaging window has closed')

    def expire(signum, frame):
        raise TimeoutError('The campaign packaging window closed')

    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, remaining - 1)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def manifest(folder):
    files = sorted(p for p in folder.rglob('*') if p.is_file() and p != folder / 'SHA256SUMS')
    return ''.join(f'{sha(p)}  {p.relative_to(folder).as_posix()}\n' for p in files)


def verify_manifest(folder):
    require((folder / 'SHA256SUMS').read_text() == manifest(folder), f'Manifest differs in {folder}')


def rows(path):
    if path.is_file():
        return path.open('rb')
    return gzip.open(path.with_name(path.name + '.gz'), 'rb')


@contextmanager
def gz_writer(path):
    with path.open('wb') as file:
        with gzip.GzipFile(filename='', mode='wb', fileobj=file, mtime=0, compresslevel=5) as gz:
            yield gz


def snapshot(attempt, dest, anchor=None):
    """Only the prefix mode may read an active attempt. Each copied prefix ends at a pinned seed."""
    cfg = read(attempt / 'config.json')
    if anchor is not None:
        require(set(cfg['lanes']) == set(anchor['lanes']), 'Anchor has a different lane roster')
    dest.mkdir()
    for name in ('config.json', 'start.json'):
        shutil.copyfile(attempt / name, dest / name)
    if anchor is None:
        shutil.copyfile(attempt / 'stop.json', dest / 'stop.json')
        if (attempt / 'finished.json').is_file():
            shutil.copyfile(attempt / 'finished.json', dest / 'finished.json')
    for name in cfg['lanes']:
        src, slot = attempt / name, dest / name
        slot.mkdir()
        for ledger in ('batches.jsonl', 'examples.jsonl'):
            with rows(src / ledger) as reader, gz_writer(slot / (ledger + '.gz')) as writer:
                if anchor is None:
                    shutil.copyfileobj(reader, writer)
                elif ledger == 'batches.jsonl':
                    limit = anchor['lanes'][name]['batches']
                    require(type(limit) is int and limit > 0, f'{name}: invalid prefix length')
                    count = 0
                    for line in itertools.islice(reader, limit):
                        require(line.endswith(b'\n'), f'{name}: incomplete committed batch')
                        writer.write(line)
                        count += 1
                    require(count == limit, f'{name}: missing anchored batches')
                else:
                    next_seed = anchor['lanes'][name]['next_seed']
                    for line in reader:
                        if not line.endswith(b'\n') or json.loads(line)['seed'] >= next_seed:
                            break
                        writer.write(line)
        if anchor is None:
            shutil.copyfile(src / 'ready.json', slot / 'ready.json')
            for receipt in ('heartbeat.json', 'done.json', 'failure.json'):
                if (src / receipt).is_file():
                    shutil.copyfile(src / receipt, slot / receipt)
            log = attempt / (name + '.log')
            if log.is_file() and log.stat().st_size:
                shutil.copyfile(log, dest / log.name)


def replay_cli(lab, folder, output, budget):
    if budget <= 0:
        return False
    cmd = [sys.executable, '-B', str(lab / 'audit.py'), str(folder), '--live', '--replay', '--out', str(output)]
    proc = subprocess.Popen(cmd, env={**os.environ, 'PYTHONHASHSEED': '0'}, start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        _, stderr = proc.communicate(timeout=budget)
    except subprocess.TimeoutExpired:
        return False
    else:
        require(proc.returncode == 0, f'Frozen replay exited {proc.returncode}: {stderr.decode(errors="replace")[-2000:]}')
        return True
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def check_replays(data, report, audit, ledger):
    require({k: v for k, v in data.items() if k != 'replays'} == report, 'Replay report differs from the independently collected ledger')
    samples = data['replays']
    require([r['lane'] for r in samples] == list(report['lanes']), 'Replay roster differs')
    for sample in samples:
        name = sample['lane']
        number = report['lanes'][name]['replay_batch']
        row = audit.ledger(ledger / name, 'batches.jsonl')[number]
        size = len(audit.ledger(ledger / name, 'examples.jsonl'))
        expected = {'lane': name, 'batch': number, 'trials': row['trials'], 'sha256': row['result_sha256'], 'examples': size}
        require(sample == expected, f'{name}: replay descriptor differs from the frozen batch')
    return samples


def prefix(attempt, output, anchor_path, lab, audit, budget=600):
    require(not output.exists(), f'Output already exists: {output}')
    anchor = read(anchor_path)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        work = Path(scratch)
        ledger = work / 'ledger'
        snap = work / 'prefix'
        snap.mkdir()
        snapshot(attempt, ledger, anchor)
        report = audit.collect(ledger, complete=False)
        require(report == anchor, 'Reconstructed immutable prefix differs from the anchor')
        example_coverage(ledger, report, audit)
        require(replay_cli(lab, ledger, snap / 'report.json', budget), 'Prefix replay exceeded its budget')
        samples = check_replays(read(snap / 'report.json'), report, audit, ledger)
        shutil.copyfile(anchor_path, snap / 'anchor.json')
        save(snap / 'selection.json', {'anchor_filename': anchor_path.name, 'anchor_sha256': sha(anchor_path),
                                       'samples': len(samples), 'method': 'frozen audit.py --live --replay on anchor batch counts'})
        (snap / 'SHA256SUMS').write_text(manifest(snap))
        snap.rename(output)


def check_configuration(ledger, lab):
    cfg = read(ledger / 'config.json')
    expected_names = sorted(p.parent.name for p in (lab / 'lanes').glob('*/experiment.py'))
    require(cfg['lanes'] == expected_names and len(expected_names) == 20, 'Frozen source and the 20-lane roster differ')
    require(cfg['seconds'] == 10800 and cfg['commit'] == SOURCE and cfg['attempt'] == 1, 'Wrong registered campaign, target or source revision')
    require(cfg['batch_seconds'] == 25 and cfg['max_gap'] == 12, 'Unexpected registered batch or maximum-gap configuration')
    return cfg


def verify_closure(closure, ledger, cfg):
    require(closure['status'] == 'user-directed cutoff' and utc(closure['hard_deadline_utc']) == CUTOFF, 'Closure reason or session deadline differs')
    require(closure['supervisor_gone'] is True and closure['workers_seen'] == len(cfg['lanes']) and closure['remaining_workers'] == [], 'Workers or supervisor still unresolved')
    require(closure['config_sha256'] == sha(ledger / 'config.json'), 'Closure binds a different configuration')
    if 'boot_id' in closure:
        require(closure['boot_id'] == cfg['boot_id'], 'Different Linux boot identity in closure')
    clocks = [closure.get(k) for k in ('workers_gone_boottime_ns', 'workers_gone_monotonic_ns')]
    if any(c is not None for c in clocks):
        require(closure.get('boot_id') == cfg['boot_id'], 'Closure clock observations lack a matching Linux boot ID')
    stop = read(ledger / 'stop.json')
    if (ledger / 'finished.json').is_file():
        require(read(ledger / 'finished.json')['status'] != 'complete', 'The controller reported the original campaign complete')
    stop_time, gone = utc(closure['stop_requested_utc']), utc(closure['workers_gone_utc'])
    require(utc(read(ledger / 'start.json')['utc']) <= stop_time <= gone <= CUTOFF, 'Invalid operator stop timeline')
    require(abs((utc(stop['utc']) - stop_time).total_seconds()) <= 1, 'Native stop and operator request times differ')
    present = [n for n in cfg['lanes'] if (ledger / n / 'done.json').is_file()]
    require(closure['graceful_done_count'] == len(present), 'Operator graceful receipt count differs')
    return gone


def ensure_closed(attempt, cfg, closure):
    require(Path(closure['attempt_path']).resolve() == attempt.resolve(), 'Closure addresses a different attempt path')
    cfg_pid = cfg['supervisor_pid']
    pid_tokens = {cfg_pid: ['run', str(attempt.parent)]}
    for name in cfg['lanes']:
        pid_tokens[read(attempt / name / 'ready.json')['pid']] = ['worker', str(attempt), name]
    for pid, tokens in pid_tokens.items():
        try:
            tokens_now = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
        except (FileNotFoundError, ProcessLookupError):
            continue
        require(not all(t.encode() in tokens_now for t in tokens), f'Campaign process {pid} still alive')


def source_manifest(lab):
    sources = sorted([lab / 'audit.py', lab / 'campaign.py', *[p for p in (lab / 'lanes').rglob('*') if p.suffix in ('.py', '.json')]])
    return ''.join(f'{sha(p)}  {p.relative_to(lab).as_posix()}\n' for p in sources)


def anchors(ledger, root, audit, prefix_dir=None):
    """Recreate each chronological prefix and compare every published metric, with posted digest if supplied."""
    output = []
    receipts = sorted(root.glob('*.json'))
    require(receipts, 'No campaign anchors available')
    for path in receipts:
        anchor = read(path)
        with tempfile.TemporaryDirectory() as scratch:
            sample_ledger = Path(scratch) / 'ledger'
            snapshot(ledger, sample_ledger, anchor)
            require(audit.collect(sample_ledger, complete=False) == anchor, f'Anchor differs: {path.name}')
            if prefix_dir and sha(prefix_dir / 'anchor.json') == sha(path):
                example_coverage(sample_ledger, anchor, audit)
                check_replays(read(prefix_dir / 'report.json'), anchor, audit, sample_ledger)
        posted = path.with_suffix('.posted')
        public = None
        if posted.is_file():
            p = read(posted)
            require(p['sha256'] == sha(path), f'Published anchor receipt differs: {posted.name}')
            public = p['url']
        output.append({'filename': path.name, 'sha256': sha(path), 'published_url': public, 'batches': anchor['batches'], 'trials': anchor['trials']})
    if prefix_dir:
        verify_manifest(prefix_dir)
        selection = read(prefix_dir / 'selection.json')
        hash_value = sha(prefix_dir / 'anchor.json')
        require(selection['samples'] == len(read(prefix_dir / 'report.json')['replays']), 'Anchored replay count differs')
        require(selection['anchor_sha256'] == hash_value and any(a['sha256'] == hash_value and a['filename'] == selection['anchor_filename'] for a in output), 'Precomputed replay is not linked to an archived anchor')
    return output


def render(report, verification, supplements):
    lanes = report['lanes']
    duration = lambda value: f'{value / 1e9:,.3f}'
    replay = verification['replay']
    closure = verification['closure']
    samples = report['replays']
    status = verification['controller_status']
    finish_note = f'The controller recorded `{status}`.' if status else 'No native controller finish receipt was available.'
    finish_link = ' · [Controller finish](ledger/finished.json)' if status else ''
    lines = ['# Twenty-lane results at the user-directed cutoff', '',
             f'The {len(lanes)} workers recorded **{report["trials"]:,} paired trials in {report["batches"]:,} complete batches**. '
             f'Their shared interval was **{duration(report["shared_ns"])} seconds**. The least credited time for any lane was **{duration(report["minimum_credited_ns"])} seconds**. '
             f'The registered target required both measures to reach 10,800 seconds. The run ended early at the user’s request.', '',
             f'The shared gate opened at {verification["timing"]["gate"]["utc"]}. The operator requested closure at {closure["stop_requested_utc"]} and observed all workers gone at '
             f'{closure["workers_gone_utc"]}. The hard session deadline was {closure["hard_deadline_utc"]}. The archived batches used {report["total_cpu_ns"]/3.6e12:.3f} CPU-hours in total. '
             f'{finish_note} The shared interval measures elapsed time from the last lane’s first batch start to the first lane’s final batch end. Credited seconds exclude checkpoint overhead. '
             f'Only committed batches contribute to these figures. [Configuration](ledger/config.json) · [Operator closure](closure.json) · [Controller stop](ledger/stop.json){finish_link}', '',
             '## Decisions by experiment', '',
             'Both policies received the same generated case and were compared with the lane’s fixed reference. Related inputs can recur across seeds. '
             'The rates describe local policies on each case generator. The timed path included case generation, both policies, reference scoring and logging. Transfer to independently written requests was measured separately. '
             '[Study design](../EXPERIMENTS.md) · [Reference-answer review](../quality/README.md) · [Blind transfer study](../transfer/README.md)', '',
             '| Lane | Paired trials | Baseline exact | Candidate exact | Baseline-only | Candidate-only | Credited seconds |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for name, row in lanes.items():
        n = row['trials']
        lines.append(f'| [{name}](../lanes/{name}/README.md) | {n:,} | {row["baseline_correct"]/n:.2%} | {row["candidate_correct"]/n:.2%} | '
                     f'{row["baseline_only"]:,} | {row["candidate_only"]:,} | {duration(row["credited_ns"])} |')
    lines += ['', '## Evidence and replay', '',
              f'The frozen audit verified {len(lanes)} complete prefix chains and their contiguous seed ranges. '
              f'All {verification["timing"]["checked_batches"]:,} recorded batch intervals passed the UTC and monotonic bounds. '
              f'The archive contains {closure["graceful_done_count"]} matching per-worker closing receipts. '
              f'The largest within-step or checkpoint gap was {max(r["max_observed_gap_ns"] for r in lanes.values())/1e9:.3f} seconds. '
              f'The configured maximum was {verification["max_gap_seconds"]} seconds. [Timing and receipt checks](verification.json) · [Post-closure host clocks](archive-clock.json) · [Published prefix anchors](anchors/)', '']
    orphan_count = sum(len(v['uncommitted_tail_seeds']) for v in verification['examples'].values())
    if orphan_count:
        lines += [f'The archive also preserves {orphan_count} examples written before their batch committed. These tail examples contribute zero trials to the measured totals. [Per-lane example coverage](verification.json)', '']
    if replay['scope'] == 'final ledger':
        lines.append(f'The independent audit regenerated the predetermined full batch for each of the {len(samples)} final ledgers, '
                     f'{sum(s["trials"] for s in samples):,} cases in total. It also regenerated all {sum(s["examples"] for s in samples):,} archived examples. '
                     'Each sampled digest and its paired outcome counts matched the stored batch. [Sample results](summary.json)')
    elif replay['scope'] == 'anchored prefix':
        lines.append(f'The independent audit regenerated one predetermined full batch per lane from the immutable prefix `{replay["anchor_filename"]}`, '
                     f'covering {sum(s["trials"] for s in samples):,} cases and all {sum(s["examples"] for s in samples):,} examples in that prefix. '
                     'Each sample is contained in the final chains. Sampling used the prefix batch counts. Final-length sampling remained unverified when the replay budget expired. '
                     '[Independent prefix report](prefix-replays/report.json) · [Sample selection](prefix-replays/selection.json)')
    else:
        lines.append('The replay budget expired with zero independently verified batches. The archive records the completed chain, receipt and time checks.')
    lines += ['', f'The experiment source was `{report["source_commit"]}`. To verify this archive and reproduce its recorded sample selection, run the commands from the repository root. '
              '[Machine-readable summary](summary.json) · [File hashes](SHA256SUMS) · [Frozen source hashes](SOURCE_SHA256SUMS)', '', '```sh',
              '(cd experiments/intent-twenty/results && sha256sum -c SHA256SUMS)',
              'python3 -B experiments/intent-twenty/results/cutoff_package.py verify experiments/intent-twenty/results --replay',
              '```', '', 'The original final-length sample selection can also be run directly.', '', '```sh',
              'python3 -B experiments/intent-twenty/audit.py experiments/intent-twenty/results/ledger --live --replay', '```']
    if supplements:
        lines += ['', '## Supplemental studies', '', 'Work outside the timed ledger contributes zero seconds to the duration figures.', '']
        lines += [f'- [{name}]({url})' for name, url in supplements]
    return '\n'.join(lines) + '\n'


def capture_archive_clock():
    before = time.monotonic_ns()
    boot = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    after = time.monotonic_ns()
    return {'observed_utc': now().isoformat(), 'linux_boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
            'monotonic_before_ns': before, 'boottime_ns': boot, 'monotonic_after_ns': after, 'ticks_per_second': os.sysconf('SC_CLK_TCK')}


def verify_host_clocks(ledger, closure, timing, report, clock, armed):
    gate = timing['gate']['monotonic_ns']
    before, boot, after = (clock[k] for k in ('monotonic_before_ns', 'boottime_ns', 'monotonic_after_ns'))
    require(clock['linux_boot_id'] == timing['linux_boot_id'], 'Packaging and campaign boot IDs differ')
    require(utc(closure['workers_gone_utc']) <= utc(clock['observed_utc']) < WORK_DEADLINE, 'Host observation outside packaging interval')
    require(0 < before <= after and before <= boot and clock['ticks_per_second'] > 0, 'Misordered post-closure host clocks')
    require(max(r['last_end_ns'] for r in report['lanes'].values()) <= before, 'Archived batch after packaging observation')
    if armed is None:
        return
    cfg = read(ledger / 'config.json')
    require(utc(armed['hard_deadline_utc']) == CUTOFF and armed['supervisor'] == cfg['supervisor_pid'], 'Guard registered a different deadline or supervisor')
    require(set(armed['workers']) == set(cfg['lanes']), 'Guard registration roster differs')
    require(utc(armed['armed_utc']) <= utc(closure['stop_requested_utc']), 'Guard armed after the operator stop')
    # Linux /proc/PID/stat reports start time in ticks since boot. The post-stop
    # BOOTTIME minus MONOTONIC bracket bounds suspend accumulated before launch.
    ticks = clock['ticks_per_second']
    last_start_bound = gate + (boot - before)
    for name, (pid, start_tick) in armed['workers'].items():
        require(pid == timing['lanes'][name]['ready_pid'] and type(start_tick) is int and start_tick > 0,
                f'{name}: guard process identity differs from ready receipt')
        require(start_tick * 10**9 <= last_start_bound * ticks, f'{name}: process start ticks fall after launch')
    require(type(armed['supervisor_tick']) is int and 0 < armed['supervisor_tick'] * 10**9 <= last_start_bound * ticks,
            'Supervisor process start ticks fall after launch')


def base_checks(ledger, closure, audit, lab):
    cfg = check_configuration(ledger, lab)
    gone = verify_closure(closure, ledger, cfg)
    report = audit.collect(ledger, complete=False)
    timing = validate_timing(ledger, report, CUTOFF, closure.get('workers_gone_boottime_ns'), closure.get('workers_gone_monotonic_ns'))
    require(all(utc(v['last_utc']) <= gone for v in report['lanes'].values()), 'A batch ended after all workers were observed gone')
    require(min(report['shared_ns'], report['minimum_credited_ns']) < cfg['seconds'] * 10**9, 'Original duration requirement was met')
    done = {name: value['batches'] for name, value in report['lanes'].items() if timing['lanes'][name]['done_receipt']}
    require(done == closure['captured_done_counts'], 'Recorded operator receipt inventory differs')
    require(sorted(closure['spooled_failure_files']) == sorted(str(p.relative_to(ledger)) for p in ledger.glob('*/failure.json')), 'Worker failure inventory differs')
    return report, timing


def example_coverage(ledger, report, audit):
    result = {}
    for name, totals in report['lanes'].items():
        examples = audit.ledger(ledger / name, 'examples.jsonl')
        previous = totals['first_seed'] - 1
        seen = set()
        covered = set()
        outside = []
        for item in examples:
            seed = item['seed']
            require(type(seed) is int and seed > previous, f'{name}: exemplar seeds out of order')
            previous = seed
            row = item['row']
            gold = audit.encode(row['gold'])
            outcome = (0 if audit.encode(row['baseline']) == gold else 2) + (0 if audit.encode(row['candidate']) == gold else 1)
            key = row['slice'], outcome
            require(item['outcome'] == outcome and key not in seen, f'{name}: invalid or duplicate exemplar outcome')
            seen.add(key)
            if seed >= totals['next_seed']:
                # Native workers write examples before their enclosing batch record.
                outside.append(seed)
            else:
                covered.add(key)
        expected = {(family, i) for family, counts in totals['slices'].items() for i, count in enumerate(counts) if count}
        require(covered <= expected and len(covered) == min(256, len(expected)) and len(seen) <= 256,
                f'{name}: exemplars do not match the committed outcome families')
        result[name] = {'archived': len(examples), 'inside_committed_seed_range': len(covered), 'uncommitted_tail_seeds': outside}
    return result


def archive_anchors(src, dest):
    dest.mkdir()
    for path in sorted(src.glob('attempt-001-*.json')):
        shutil.copyfile(path, dest / path.name)
        posted = path.with_suffix('.posted')
        if posted.is_file():
            shutil.copyfile(posted, dest / posted.name)


def final(args, audit):
    attempt, output, lab = args.attempt.resolve(), args.output.resolve(), args.lab.resolve()
    require(not output.exists(), f'Output already exists: {output}')
    closure = read(args.closure)
    cfg = check_configuration(attempt, lab)
    verify_closure(closure, attempt, cfg)
    ensure_closed(attempt, cfg, closure)
    clock = capture_archive_clock()
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        work = Path(scratch)
        stage = work / 'results'
        stage.mkdir()
        ledger = stage / 'ledger'
        snapshot(attempt, ledger)
        shutil.copyfile(args.closure, stage / 'closure.json')
        report, timing = base_checks(ledger, closure, audit, lab)
        save(stage / 'archive-clock.json', clock)
        armed = args.closure.parent / 'cutoff-armed.json'
        if armed.is_file():
            shutil.copyfile(armed, stage / 'guard-armed.json')
        verify_host_clocks(ledger, closure, timing, report, clock, read(armed) if armed.is_file() else None)
        archive_anchors(args.anchors, stage / 'anchors')
        backup = None
        if args.prefix:
            backup = stage / 'prefix-replays'
            shutil.copytree(args.prefix, backup)
        checked_anchors = anchors(ledger, stage / 'anchors', audit, backup)
        available = min(args.final_replay_seconds, (WORK_DEADLINE - now()).total_seconds() - 20)
        final_replay = replay_cli(lab, ledger, work / 'final-replays.json', available)
        if final_replay:
            samples = check_replays(read(work / 'final-replays.json'), report, audit, ledger)
            replay = {'scope': 'final ledger', 'status': 'verified', 'method': 'frozen audit.py --live --replay'}
        elif backup:
            samples = read(backup / 'report.json')['replays']
            selection = read(backup / 'selection.json')
            replay = {'scope': 'anchored prefix', 'status': 'verified for anchored selection only', 'anchor_filename': selection['anchor_filename'],
                      'anchor_sha256': selection['anchor_sha256'], 'final_replay': 'time budget expired'}
        else:
            samples = []
            replay = {'scope': 'none', 'status': 'final replay time budget expired'}
        summary = {**report, 'status': 'user-directed cutoff', 'duration_requirement_met': False, 'replay_scope': replay['scope'], 'replays': samples}
        save(stage / 'summary.json', summary)
        controller_status = read(ledger / 'finished.json')['status'] if (ledger / 'finished.json').is_file() else None
        checks = {'examples': example_coverage(ledger, report, audit), 'controller_status': controller_status, 'timing': timing, 'closure': closure, 'anchors': checked_anchors, 'replay': replay, 'max_gap_seconds': cfg['max_gap'],
                  'frozen_source_commit': cfg['commit'], 'registered_duration_seconds': cfg['seconds'], 'duration_requirement_met': False}
        save(stage / 'verification.json', checks)
        (stage / 'SOURCE_SHA256SUMS').write_text(source_manifest(lab))
        for helper in ('cutoff_package.py', 'cutoff_timing.py'):
            shutil.copyfile(HERE / helper, stage / helper)
        (stage / 'README.md').write_text(render(summary, checks, args.supplement))
        (stage / 'SHA256SUMS').write_text(manifest(stage))
        verify_manifest(stage)
        # No incomplete archive becomes visible if an audit fails or the deadline arrives.
        stage.rename(output)
        print(f'{output}: {replay["scope"]}, {len(samples)} independently replayed batches and {report["trials"]:,} committed paired trials')


def verify(args, audit):
    folder, lab = args.results, args.lab.resolve()
    verify_manifest(folder)
    require((folder / 'SOURCE_SHA256SUMS').read_text() == source_manifest(lab), 'Frozen implementation hashes differ from this source tree')
    ledger = folder / 'ledger'
    closure = read(folder / 'closure.json')
    report, timing = base_checks(ledger, closure, audit, lab)
    clock = read(folder / 'archive-clock.json')
    armed = folder / 'guard-armed.json'
    verify_host_clocks(ledger, closure, timing, report, clock, read(armed) if armed.is_file() else None)
    summary = read(folder / 'summary.json')
    evidence = read(folder / 'verification.json')
    backup = folder / 'prefix-replays'
    anchor_list = anchors(ledger, folder / 'anchors', audit, backup if backup.is_dir() else None)
    controller_status = read(ledger / 'finished.json')['status'] if (ledger / 'finished.json').is_file() else None
    require(evidence['controller_status'] == controller_status, 'Raw finish receipt status differs')
    require(evidence['examples'] == example_coverage(ledger, report, audit), 'Archived exemplar coverage differs')
    require(evidence['timing'] == timing and evidence['anchors'] == anchor_list and evidence['closure'] == closure, 'Timing, closure or anchor verification record differs')
    require(summary['status'] == 'user-directed cutoff' and summary['duration_requirement_met'] is False and evidence['duration_requirement_met'] is False, 'Wrong completion status')
    require({k: v for k, v in summary.items() if k not in ('status', 'duration_requirement_met', 'replay_scope', 'replays')} == report, 'Published aggregate differs from frozen audit')
    scope = evidence['replay']['scope']
    require(summary['replay_scope'] == scope, 'Replay scope differs')
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        if scope == 'anchored prefix':
            reference = read(backup / 'anchor.json')
            require(evidence['replay']['anchor_sha256'] == sha(backup / 'anchor.json'), 'Wrong sample anchor')
            sample_dir = work / 'ledger'
            snapshot(ledger, sample_dir, reference)
        elif scope == 'final ledger':
            reference, sample_dir = report, ledger
        else:
            require(scope == 'none' and not summary['replays'], 'Invalid replay claim')
            reference, sample_dir = None, None
        if reference is not None:
            check_replays({**reference, 'replays': summary['replays']}, reference, audit, sample_dir)
            if args.replay:
                require(replay_cli(lab, sample_dir, work / 'repeat.json', args.replay_seconds), 'Replay verification timed out')
                require(read(work / 'repeat.json') == {**reference, 'replays': summary['replays']}, 'Independent reconstruction differs')
    print(f'Verified {len(report["lanes"])} lanes, {report["batches"]:,} batches and {len(anchor_list)} immutable prefixes. Recorded replay scope: {scope}.')


def supplement_arg(value):
    label, separator, path = value.partition('=')
    if not (label and separator and path):
        raise argparse.ArgumentTypeError('Use LABEL=PATH')
    return label, path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    a = subs.add_parser('prefix', help='Independently reproduce a public immutable anchor and sample each lane')
    a.add_argument('attempt', type=Path)
    a.add_argument('output', type=Path)
    a.add_argument('--anchor', type=Path, required=True)
    a.add_argument('--replay-seconds', type=int, default=600)
    b = subs.add_parser('final', help='Atomically package a fully stopped campaign before the user cutoff')
    b.add_argument('attempt', type=Path)
    b.add_argument('output', type=Path)
    b.add_argument('--closure', required=True, type=Path)
    b.add_argument('--anchors', type=Path, default=HERE / 'anchors')
    b.add_argument('--prefix', type=Path)
    b.add_argument('--final-replay-seconds', type=int, default=100)
    b.add_argument('--supplement', type=supplement_arg, action='append', default=[])
    c = subs.add_parser('verify', help='Recheck a published archive offline, optionally regenerate every recorded sampled case')
    c.add_argument('results', type=Path)
    c.add_argument('--replay', action='store_true')
    c.add_argument('--replay-seconds', type=int, default=1800)
    for subparser in (a, b, c):
        subparser.add_argument('--lab', type=Path, default=DEFAULT_LAB, help='Directory containing the frozen audit.py and lane sources')
    args = parser.parse_args()
    sys.path.insert(0, str(args.lab.resolve()))
    import audit
    if args.command == 'verify':
        verify(args, audit)
    elif args.command == 'prefix':
        with hard_deadline(WORK_DEADLINE):
            prefix(args.attempt, args.output, args.anchor, args.lab.resolve(), audit, args.replay_seconds)
    else:
        with hard_deadline(WORK_DEADLINE):
            final(args, audit)


if __name__ == '__main__':
    main()
