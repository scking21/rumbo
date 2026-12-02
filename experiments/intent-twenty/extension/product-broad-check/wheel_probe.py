"""Use the free supplemental lane for CI's offline installed-wheel command."""
import argparse
from datetime import datetime,timezone
import json,os
from pathlib import Path
import signal,subprocess,time,re
def now():return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--checkouts",type=Path,required=True)
    p.add_argument("--python",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seconds",type=int,default=142)
    a=p.parse_args();out=a.out.resolve();end=time.monotonic()+a.seconds
    env=dict(os.environ,PIP_NO_INDEX="1",PIP_DISABLE_PIP_VERSION_CHECK="1",PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH",None)
    receipt=[]
    for side in ("base","v2"):
        cmd=["nice","-n","8",str(a.python.absolute()),"scripts/verify_installed_wheel.py"]
        wall=max(1,min(a.seconds/2,end-time.monotonic()))
        fn=out/"logs"/("wheel-probe-"+side+".log")
        row={"side":side,"command":cmd,"cwd":str((a.checkouts/side).resolve()),"log":"logs/"+fn.name,"start":now(),"timeout_seconds":wall}
        receipt.append(row)
        with fn.open("w") as log:
            start=time.monotonic();proc=subprocess.Popen(cmd,cwd=row["cwd"],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                proc.wait(timeout=wall);state="complete"
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=2)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                state="timed_out"
        text=fn.read_text(errors="replace"); row.update(end=now(),status=state,exit_code=proc.returncode,wall_seconds=round(time.monotonic()-start,3),
            unittest_summaries=re.findall(r"^Ran (\d+) tests? in ([0-9.]+)s",text,re.M),reports=[json.loads(l) for l in text.splitlines() if l.startswith('{"installed_tests":')])
        temp=out/"wheel_probe.tmp";temp.write_text(json.dumps(receipt,indent=2)+"\n");temp.replace(out/"wheel_probe.json")
