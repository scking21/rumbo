import json
from pathlib import Path
from candidate import render
D=Path(__file__).resolve().parent
SMOKE=D.parents[1]/"handoff-lookup-trial"/"frozen"
keys=json.loads((SMOKE/"reference.json").read_text())
out=[]
for code,key in sorted(keys.items()):
    folder=SMOKE/code
    r=json.loads((folder/"record.json").read_text())
    before=(folder/"plain.txt").read_text()
    after=render(r,before)
    qt=json.dumps(key["quote"],ensure_ascii=False)
    out.append(dict(code=code,adapter=key["adapter"],before=len(before),after=len(after),
                    raw_quote_before=qt in before,raw_quote_after=qt in after))
assert all(x["after"]<=x["before"] and x["raw_quote_after"] for x in out)
(D/"dev-smoke.json").write_text(json.dumps(out,indent=2)+"\n")
