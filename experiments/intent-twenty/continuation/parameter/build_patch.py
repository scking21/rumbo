"""Reproduce the complete single-patch installation on the pinned original source."""
import difflib
import sys
import tarfile
import tempfile
from pathlib import Path
import replay

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        temp=Path(td)
        with tarfile.open(replay.FROZEN/"upstream-build-inputs.tar.gz") as archive:
            clean={f:archive.extractfile(f).read().decode() for f in ("rumbo/scripts/record.py","openai-plugin/rumbo/scripts/commitments.py")}
        replay.build(temp)
        for name,text in clean.items():
            new=(temp/"parameter"/name).read_text()
            sys.stdout.writelines(difflib.unified_diff(text.splitlines(True),new.splitlines(True),fromfile="a/"+name,tofile="b/"+name))
