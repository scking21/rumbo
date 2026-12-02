"""Check frozen bytes, reader chronology, scoreboard, and optionally both real adapters."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from receipts import hashes,digest
from operations import transaction
B=Path(__file__).resolve().parent
def rows(p):
    return [json.loads(line) for line in p.read_text().splitlines()]
def stamp(s):
    return dt.datetime.fromisoformat(s)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,help='Git repo containing pinned 33e4da4, to regenerate native outputs.')
    a=p.parse_args()
    f=json.loads((B/'freeze.json').read_text())
    reg=json.loads((B/'registration.json').read_text())
    closure=json.loads((B/'closure.json').read_text())
    assert stamp(f['frozen_utc'])<stamp(reg['registered_utc'])<stamp(closure['closed_utc'])
    for d in [f['sha256'],reg['source_sha256'],closure['sha256']]:
        for name,h in d.items():
            assert digest(B/name)==h,name
    assert hashes(B/'rendered')==reg['rendered_sha256']
    ev=rows(B/'evidence/events.jsonl')
    materialized={}
    for e in ev:
        if e['kind']=='submit' and e['accepted']:
            file=f"{e['reader']}/{e['case']}-{e['adapter']}.json"
            assert file not in materialized
            materialized[file]=transaction(e['reader'],e['case'],e['adapter'],e['args'][1])
    assert hashes(B/'evidence/operations')==closure['operations_sha256']
    assert set(materialized)==set(closure['operations_sha256'])
    for file,value in materialized.items():
        assert json.loads((B/'evidence/operations'/file).read_text())==value
    dispatch={r['reader']:r for r in rows(B/'evidence/dispatch.jsonl')}
    returns={r['reader']:r for r in rows(B/'evidence/returns.jsonl')}
    for r,entry in dispatch.items():
        owned=[e for e in ev if e['reader']==r]
        assert stamp(reg['registered_utc'])<=stamp(entry['dispatch_window_start_utc'])
        assert entry['fork_turns']=='none'
        if owned:
            assert stamp(entry['dispatch_window_start_utc'])<=min(stamp(e['utc']) for e in owned)
        if r in returns:
            assert any(e['kind']=='complete' for e in owned)
            assert max(stamp(e['utc']) for e in owned)<=stamp(returns[r]['coordinator_receipt_logged_utc'])
    assert all(e['reader'] in dispatch and stamp(e['utc'])<stamp(closure['closed_utc']) for e in ev)
    with tempfile.TemporaryDirectory(dir=B) as tmp:
        tmp=Path(tmp)
        subprocess.run([sys.executable,'-B',str(B/'score.py'),'--out',str(tmp/'scored')],check=True)
        assert (tmp/'scored/scores.json').read_bytes()==(B/'evidence/scores.json').read_bytes()
        if a.repo:
            fixtures=tmp/'fixtures';fixtures.mkdir()
            for case in sorted((B/'rendered').iterdir()):
                if case.is_dir():
                    dest=fixtures/case.name;dest.mkdir()
                    for name in ('record.json','key.json','desk.txt'):
                        shutil.copyfile(case/name,dest/name)
            subprocess.run([sys.executable,'-B',str(B/'render.py'),'--repo',str(a.repo),
                            '--fixtures',str(fixtures),'--output',str(tmp/'independent-render')],check=True)
            assert hashes(tmp/'independent-render')==reg['rendered_sha256']
    print('Verified candidate/registration/closure hashes, reader chronology and exact score replay.'+
          (' Regenerated all native views and lookups byte for byte.' if a.repo else ''))
if __name__=='__main__':
    main()
