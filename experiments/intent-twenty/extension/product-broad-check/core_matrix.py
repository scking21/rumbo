"""Replay CI's complete stdlib core-floor file selection on the available interpreter."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time

FILES=("test_core.py","test_protocol.py","test_demo.py","test_backup.py","test_installed.py",
       "test_readonly_verify.py","test_artifact_json_policy.py","test_json_check_cache.py",
       "test_decision_clock.py","test_http_disconnect.py","test_diagnostics.py")
def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
def run(args):
    out=args.out.resolve()
    (out/"logs").mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,PIP_NO_INDEX="1",PIP_DISABLE_PIP_VERSION_CHECK="1",PYTHONDONTWRITEBYTECODE="1",
             NO_PROXY="127.0.0.1,localhost,::1",no_proxy="127.0.0.1,localhost,::1")
    env.pop("PYTHONPATH",None)
    lim=time.monotonic()+60*args.minutes
    receipt=[]
    for i,file in enumerate(FILES):
        for side in (("base","v2") if i%2==0 else ("v2","base")):
            cwd=(args.checkouts/side).resolve()
            cmd=["nice","-n","8",str(args.python.absolute()),"-m","unittest","discover","-s","tests","-p",file,"-v"]
            item={"module":file,"side":side,"cwd":str(cwd),"command":cmd}
            receipt.append(item)
            left=min(85,lim-time.monotonic())
            if left<2:
                item["status"]="not_started_cutoff"
            else:
                log=out/"logs"/f"core-{side}-{file[:-3]}.log"
                start=time.monotonic()
                item.update(start=now(),log="logs/"+log.name,timeout_seconds=round(left,3))
                with log.open("w") as f:
                    proc=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
                    try:
                        proc.wait(timeout=left)
                        state="complete"
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid,signal.SIGTERM)
                        try:proc.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                        state="timed_out"
                text=log.read_text(errors="replace")
                count=re.search(r"^Ran (\d+) tests? in ([\d.]+)s",text,re.M)
                item.update(status=state,end=now(),rc=proc.returncode,wall_seconds=round(time.monotonic()-start,3),
                            tests=int(count[1]) if count else None,
                            failures=re.findall(r"^(?:FAIL|ERROR): (.+)$",text,re.M),
                            summary=[s for s in text.splitlines() if s=="OK" or s.startswith(("OK (","FAILED ("))])
            temp=out/"core_matrix.tmp"
            temp.write_text(json.dumps(receipt,indent=2)+"\n")
            temp.replace(out/"core_matrix.json")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkouts",type=Path,required=True)
    p.add_argument("--python",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--minutes",type=float,default=7)
    run(p.parse_args())
