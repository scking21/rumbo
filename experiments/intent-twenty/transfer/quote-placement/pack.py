"""Build a deterministic local evidence ZIP with no launch tokens, sockets, or smoke service state."""
from pathlib import Path
import hashlib
import json
import zipfile
B=Path(__file__).resolve().parent
files=['REPORT.md','REPLAY.md','PROTOCOL.md','candidate.py','freeze.json','development.py','dev-smoke.json',
       'render.py','allocate.py','allocation.json','instructions.txt','client.py','operations.py','service.py',
       'receipts.py','registration.json','replay.py','closure.json','score.py','pack.py','audit_packet.py','replay_all.py','describe_pairs.py','message_audit.py','close_services.py','export_cases.py']
paths=[B/f for f in files]
for directory in ['rendered','evidence']:
    paths.extend(p for p in (B/directory).rglob('*') if p.is_file())
for directory in ['audit','author']:
    if (B/directory).exists():
        paths.extend(p for p in (B/directory).rglob('*') if p.is_file())
stress=B/'stress'
stress_names=['PROTOCOL.md','candidate.py','freeze.json','development.py','dev-smoke.json','render.py','allocate.py','allocation.json','instructions.txt','client.py','operations.py','service.py','receipts.py','registration.json','replay.py','closure.json','score.py','pressure.py','pressure-freeze.json','STRESS-PROTOCOL.md']
paths.extend(stress/name for name in stress_names)
for directory in ['rendered','evidence']:
    paths.extend(p for p in (stress/directory).rglob('*') if p.is_file())
digests={str(p.relative_to(B)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
manifest=B/'MANIFEST.sha256'
manifest.write_text(''.join(f'{digests[n]}  {n}\n' for n in sorted(digests)))
paths.append(manifest)
archive=B/'quote-placement.zip'
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for p in sorted(paths):
        info=zipfile.ZipInfo(str(p.relative_to(B)),date_time=(2026,12,1,0,0,0))
        info.compress_type=zipfile.ZIP_DEFLATED
        info.external_attr=0o600<<16
        z.writestr(info,p.read_bytes())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    secrets=[]
    for root in [B,B/'stress']:
        credentials=root/'live/keys.json'
        if credentials.exists():
            secrets.extend(tok.encode() for tok in json.loads(credentials.read_text()))
    for name in z.namelist():
        assert not any(piece in name.split('/') for piece in ['live','smoke-input','smoke-service','audit-input'])
        content=z.read(name)
        assert all(token not in content for token in secrets)
    assert set(z.namelist())=={str(p.relative_to(B)) for p in paths}
print(archive.stat().st_size,hashlib.sha256(archive.read_bytes()).hexdigest())
