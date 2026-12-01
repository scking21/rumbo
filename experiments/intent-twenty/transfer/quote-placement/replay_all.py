"""Reproduce author provenance, source audit, both cohorts, the uniform stress load and results."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
B=Path(__file__).resolve().parent
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path)
    a=p.parse_args()
    for line in (B/'MANIFEST.sha256').read_text().splitlines():
        h,filename=line.split('  ',1)
        assert sha(B/filename)==h,filename
    author=B/'author/AUTHOR-SHA256SUMS'
    assert sha(author)=='19e571ca21005e35aa462e704b84fc938ba8258ff4e8982d7d1e08dde80651be'
    for line in author.read_text().splitlines():
        h,name=line.split(maxsplit=1)
        assert sha(B/'rendered'/Path(name).relative_to('cases'))==h
    subprocess.run([sys.executable,'-B',str(B/'audit/verify.py')],check=True)
    reg=json.loads((B/'stress/pressure-freeze.json').read_text())
    for name,h in reg['source_sha256'].items():
        assert sha(B/'stress'/name)==h
    assert reg['registered_utc']<json.loads((B/'registration.json').read_text())['registered_utc']
    for root in [B,B/'stress']:
        argv=[sys.executable,'-B',str(root/'replay.py')]
        if a.repo:argv+=['--repo',str(a.repo.resolve())]
        subprocess.run(argv,check=True)
    with tempfile.TemporaryDirectory(dir=B) as tmp:
        out=Path(tmp)/'pressure'
        subprocess.run([sys.executable,'-B',str(B/'stress/pressure.py'),str(B/'rendered'),str(out)],check=True)
        details=Path(tmp)/'cohort-detail.json'
        subprocess.run([sys.executable,'-B',str(B/'describe_pairs.py'),str(details)],check=True)
        assert details.read_bytes()==(B/'evidence/cohort-detail.json').read_bytes()
        flat=Path(tmp)/'case-results.csv'
        subprocess.run([sys.executable,'-B',str(B/'export_cases.py'),str(flat)],check=True)
        assert flat.read_bytes()==(B/'evidence/case-results.csv').read_bytes()
        for c in out.iterdir():
            for f in c.iterdir():
                assert sha(f)==sha(B/'stress/rendered'/c.name/f.name)
    print('Verified original author bytes, independent reference reconstruction, and identical pressure transformation for all cases.')
if __name__=='__main__':
    main()
