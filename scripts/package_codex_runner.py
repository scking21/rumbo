"""Package only the opt-in local Codex runner companion. Never installs, registers hooks, or uploads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

NAME='rumbo-codex-runner'
MEMBERS=('.codex-plugin/plugin.json','README.md','hooks/hooks.json','scripts/runner.py','scripts/finalize.py','skills/observe-codex-run/SKILL.md')
def build(root,target):
    root=Path(root); p=root/'openai-plugin'/NAME; target=Path(target)
    if p.is_symlink() or p.parent.is_symlink():raise ValueError('unexpected source link')
    candidates=list(p.rglob('*'))
    if any(q.is_symlink() for q in candidates):raise ValueError('unexpected source link')
    if {q.relative_to(p).as_posix() for q in candidates if q.is_file()}!=set(MEMBERS):raise ValueError('unexpected or missing source')
    if (root/'LICENSE').is_symlink():raise ValueError('unexpected license link')
    files={q:(p/q).read_bytes() for q in MEMBERS};files['LICENSE']=(root/'LICENSE').read_bytes()
    if any(len(x)>131072 for x in files.values()):raise ValueError('oversize source')
    files['integrity.json']=(json.dumps({q:hashlib.sha256(b).hexdigest() for q,b in sorted(files.items())},indent=2)+'\n').encode()
    # Restrict publication to an explicitly named output ZIP; never overwrite a source file.
    if target.suffix!='.zip' or not target.parent.is_dir() or target.is_symlink():raise ValueError('expected output ZIP')
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.rumbo-runner-package-') as td:
        tmp=Path(td)/'package.zip'
        with zipfile.ZipFile(tmp,'w') as z:
            for q,b in sorted(files.items()):
                info=zipfile.ZipInfo(NAME+'/'+q,(2026,1,1,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
                z.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        digest=hashlib.sha256(tmp.read_bytes()).hexdigest();os.replace(tmp,target)
    return digest
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--output',type=Path,required=True);args=a.parse_args()
    print(build(Path(__file__).resolve().parents[1],args.output))
