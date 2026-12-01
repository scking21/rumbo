"""Build a path-stable package manifest of the study's portable files."""
import hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
out=ROOT/'SHA256SUMS'
def included(path):
    return path.is_file() and path!=out and '__pycache__' not in path.parts and path.suffix!='.pyc'
entries=[]
for p in sorted(x for x in ROOT.rglob('*') if included(x)):
    entries.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(ROOT).as_posix())
out.write_text('\n'.join(entries)+'\n')
print(len(entries),'files',hashlib.sha256(out.read_bytes()).hexdigest())
