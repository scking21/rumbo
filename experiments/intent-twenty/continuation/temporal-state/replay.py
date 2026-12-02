"""Verify the published shards and retained raw evidence with standard Python 3."""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def replay(full=False, metrics=True):
    manifest = json.loads((ROOT / 'freeze.json').read_text())
    index = json.loads((ROOT / 'packed-index.json').read_text())
    from sample_profile import profile
    if json.loads(json.dumps(profile())) != json.loads((ROOT/'sample-profile.json').read_text()):
        raise RuntimeError('sample textual profile differs')
    from run import PILOT_BASE, batch
    if hashlib.sha256(batch(0, PILOT_BASE)).hexdigest() != manifest['pilot_raw_sha256']:
        raise RuntimeError('pilot digest differs')
    previous_end_mono = previous_end_cpu = 0.0
    previous_end_utc = None
    with (ROOT / 'batches.jsonl').open() as ledger:
        for line in ledger:
            row = json.loads(line)
            start = datetime.datetime.fromisoformat(row['start_utc'])
            end = datetime.datetime.fromisoformat(row['end_utc'])
            if previous_end_utc is not None and start < previous_end_utc:
                raise RuntimeError('UTC timestamps reverse across batches')
            if end < start or not (previous_end_mono <= row['start_monotonic'] <= row['end_monotonic']):
                raise RuntimeError('invalid wall interval')
            if not (previous_end_cpu <= row['cpu_before'] <= row['cpu_after']):
                raise RuntimeError('invalid CPU interval')
            previous_end_mono = row['end_monotonic']
            previous_end_cpu = row['cpu_after']
            previous_end_utc = end
    with tempfile.TemporaryDirectory(prefix='scoped-edit-replay-') as temp_name:
        work = pathlib.Path(temp_name)
        raw = work / 'raw'
        raw.mkdir()
        for name in [*manifest['source_sha256'], 'freeze.json', 'close.json', 'batches.jsonl']:
            if pathlib.Path(name).name != name:
                raise RuntimeError('invalid source filename')
            shutil.copyfile(ROOT / name, work / name)
        next_batch = 0
        for shard in index['shards']:
            name = shard['filename']
            if not re.fullmatch(r'batches-[0-9]+-[0-9]+\.zip', name):
                raise RuntimeError('invalid shard filename')
            path = ROOT / 'shards' / name
            if digest(path) != shard['sha256']:
                raise RuntimeError(f'archive hash differs for {name}')
            with zipfile.ZipFile(path) as arc:
                members = arc.namelist()
                if shard['start'] != next_batch or len(members) != shard['count']:
                    raise RuntimeError(f'wrong batch interval in {name}')
                for member in members:
                    if member != f'{next_batch:05}.z':
                        raise RuntimeError(f'unexpected or unordered member {member}')
                    (raw / member).write_bytes(arc.read(member))
                    next_batch += 1
        if next_batch != index['batches']:
            raise RuntimeError('incomplete archive')
        args = [sys.executable, str(work/'run.py'), 'verify-all' if full else 'verify']
        subprocess.run(args, cwd=work, check=True)
        if metrics:
            subprocess.run([sys.executable, str(work/'analysis.py')], cwd=work, check=True)
            if digest(work / 'results.json') != digest(ROOT / 'results.json'):
                raise RuntimeError('recomputed metrics differ')
        print(f'{next_batch} packaged batches verified; metrics recomputed={metrics}',flush=True)

if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--all', action='store_true', help='regenerate every measured case')
    args.add_argument('--skip-metrics', action='store_true', help='skip recomputing results.json')
    opts = args.parse_args()
    replay(opts.all, not opts.skip_metrics)
