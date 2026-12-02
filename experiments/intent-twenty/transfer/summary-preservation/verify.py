"""Verify the three phase commitments and byte-for-byte replay of released outputs."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def verify_manifest(filename):
    manifest = ROOT / 'audit' / filename
    for entry in manifest.read_text().splitlines():
        digest, relative = entry.split(maxsplit=1)
        path = ROOT / relative
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Digest differs for {relative}")


def replay(mode, names, saved_directory, scratch_directory):
    subprocess.run(
        [sys.executable, str(ROOT / 'runner.py'), mode, '--root', str(ROOT),
         '--out', str(scratch_directory)], check=True,
    )
    for name in names:
        if (scratch_directory / name).read_bytes() != (ROOT / saved_directory / name).read_bytes():
            raise ValueError(f"Replay differs for {saved_directory}/{name}")


def main():
    for filename in ('registration.sha256', 'encoder-phase.sha256', 'decoder-phase.sha256'):
        verify_manifest(filename)
    with tempfile.TemporaryDirectory(prefix='.handoff-replay-', dir=ROOT) as work:
        replay('pack', ('D1.json', 'D2.json'), 'packets/decoders', Path(work) / 'packets')
        replay('score', ('ledger.json', 'report.json'), 'results', Path(work) / 'score')
    print('All three SHA-256 manifests match; both decoder packets, the ledger and the report replay exactly.')


if __name__ == '__main__':
    main()
