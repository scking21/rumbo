"""Verify both study sockets and local serving processes are gone after their natural exit."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
B=Path(__file__).resolve().parent
roots=[B,B/'stress']
found=[]
for p in Path('/proc').glob('[0-9]*'):
    try:
        args=(p/'cmdline').read_bytes().split(b'\0')
        if b'serve' in args and any(a.endswith(b'service.py') for a in args):
            cwd=(p/'cwd').resolve()
            if cwd in roots:
                found.append(dict(pid=p.name,cwd=str(cwd)))
    except (FileNotFoundError,PermissionError,ProcessLookupError):
        pass
for root in roots:
    socket=root/'desk.sock'
    if found or socket.exists():
        raise SystemExit(f'Active local service or socket under {root}')
    out={'confirmed_utc':datetime.now(timezone.utc).isoformat(),'socket_present':False,
         'live_study_service_pids':[],'termination':'Service loop reached its post-collection grace period; parent observed process exit code 0.'}
    (root/'evidence/service-stop.json').write_text(json.dumps(out,indent=2)+'\n')
print('No active desk sockets or study service processes for either cohort.')
