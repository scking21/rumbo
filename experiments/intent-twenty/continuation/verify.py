"""Verify the published reader evidence, lookup results, and timed experiment."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent


def hash_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_manifests():
    checked = 0
    for pattern in ('SHA256SUMS', 'MANIFEST.sha256'):
        for manifest in sorted(ROOT.rglob(pattern)):
            for entry in manifest.read_text().splitlines():
                digest, relative = entry.split(maxsplit=1)
                path = (manifest.parent / relative.removeprefix('*')).resolve()
                if not path.is_relative_to(manifest.parent) or hash_file(path) != digest:
                    raise ValueError(f'Manifest mismatch for {path}')
                checked += 1
    print(f'Checked {checked:,} SHA-256 file entries in study manifests.')


def run(folder, *args):
    result = subprocess.run([sys.executable, '-B', *map(str, args)], cwd=folder,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        sys.stderr.buffer.write(result.stdout + result.stderr)
        raise RuntimeError(f'{folder.name}/{args[0]} failed with exit {result.returncode}')
    print(f'Passed {folder.name}/{args[0]}')
    return result.stdout


def same(left, right):
    if left != right:
        raise ValueError('A replay produced different results from the archived file.')


def verify(source):
    verify_manifests()
    source = source.resolve()
    with tempfile.TemporaryDirectory(prefix='rumbo-intent-check-') as name:
        temp = Path(name)
        # Some research scorers write derived files. Give them disposable copies.
        for folder in ('handoff', 'open-audit'):
            study = temp / folder
            shutil.copytree(ROOT / folder, study)
            run(study, 'verify.py' if folder == 'open-audit' else 'audit.py')
            if folder == 'handoff':
                for stage in ('stage1', 'stage2', 'control'):
                    run(study, 'seal.py', stage)
            run(study, 'score.py')
            for row in (study/'SHA256SUMS').read_text().splitlines():
                digest, relative=row.split(maxsplit=1)
                same(hash_file(study/relative), digest)
        run(ROOT/'native','replay.py')
        run(ROOT/'reopen','replay.py','--from-receipts')
        run(ROOT/'question-audit','replay.py','--verify')
        run(ROOT/'dialogue-audit','score.py',source,'--verify')
        run(ROOT/'modal','replay.py',source)
        run(ROOT/'modal/contract','replay_v2.py',source)
        run(ROOT/'modal/contract','test_contract.py')
        run(ROOT/'parameter','verify.py')
        prospective = ROOT/'parameter/prospective'
        audit = temp/'lookup-audit.json'
        run(prospective,'audit_transfer.py','--out',audit)
        same(audit.read_bytes(), (prospective/'evidence/raw-audit.json').read_bytes())
        reader = prospective/'semantic-extra'
        run(reader,'score.py','--out',audit)
        same(audit.read_bytes(), (reader/'results.json').read_bytes())
        run(ROOT/'lookup-cost','replay.py','--verify')
        independent=run(ROOT/'cross-check','check.py',source)
        same(independent,(ROOT/'cross-check/results.json').read_bytes())
        run(ROOT/'stress-wording','score.py','--verify')
        run(ROOT/'stress-native','score.py','--verify')
        run(ROOT/'temporal-state','replay.py')
        replay = ROOT/'checkpoint-replay'
        final = run(replay,'replay.py',ROOT/'temporal-state',replay/'checkpoint.json',replay/'comment.json')
        same(json.loads(final), json.loads((replay/'results.json').read_bytes()))
        run(ROOT/'full-replay','verify.py','--verify')
    print('Archived results verified. The per-study reports link commands for new model judgments or fresh CLI builds.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('annotations',type=Path,help='The pinned upstream DiaSumFact annotations.json')
    verify(parser.parse_args().annotations)
