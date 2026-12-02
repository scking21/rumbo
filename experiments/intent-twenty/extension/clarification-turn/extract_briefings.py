"""Select the eight unchanged public case briefings and both source records."""
import argparse
import hashlib
import json
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original_public',type=Path)
    p.add_argument('replies',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    def get(n):return json.loads((a.original_public/n).read_bytes())
    cases={c['id']:c for c in get('cases.json')}
    sources=get('sources.json')
    operations=get('operations.json')
    ids={r['case_id'] for r in json.loads(a.replies.read_bytes())}
    result={}
    for cid in sorted(ids):
        c=cases[cid]
        result[cid]={'brief':c,'records':[{**ref,**sources[ref['id']]} for ref in c['records']],'operations':operations[cid]}
    a.output.write_text(json.dumps(result,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
