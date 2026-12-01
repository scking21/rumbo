"""Independently reproduce the frozen score tables and check their bytes."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
manifest = root / "receipts/bundle.sha256"
if manifest.exists():
    for line in manifest.read_text().splitlines():
        expected, relative = line.split("  ", 1)
        path = root / relative
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, relative
with tempfile.TemporaryDirectory() as temp:
    dest = Path(temp)
    subprocess.run([sys.executable, str(root/"program/score.py"), "--dest", str(dest)], check=True)
    expected = {p.name for p in (root/"output").iterdir() if p.is_file()}
    assert expected == {p.name for p in dest.iterdir()}, "Score file inventories differ"
    for name in sorted(expected):
        assert (dest/name).read_bytes() == (root/"output"/name).read_bytes(), name
    print("All", len(expected), "score files reproduced byte for byte.")
