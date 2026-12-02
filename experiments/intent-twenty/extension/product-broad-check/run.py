"""Run two isolated local CI lanes with a shared cutoff, capturing complete logs."""
import argparse
import concurrent.futures
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

def stamp(path,data):
    t=path.with_suffix(".tmp")
    t.write_text(json.dumps(data,indent=2)+"\n")
    t.replace(path)

def lane(name,checkout,python,output,deadline):
    work=output/"logs"
    work.mkdir(exist_ok=True)
    env=dict(os.environ,RUMBO_BROWSER_TESTS="1",RUMBO_BROWSER_EXECUTABLE="/usr/bin/chromium",
             RUMBO_SCREENSHOT_DIR=str(output.parent/"screenshots"/name),PIP_NO_INDEX="1",
             PIP_DISABLE_PIP_VERSION_CHECK="1",PYTHONDONTWRITEBYTECODE="1",
             NO_PROXY="127.0.0.1,localhost,::1",no_proxy="127.0.0.1,localhost,::1")
    env.pop("PYTHONPATH",None)
    plan=[("strict",checkout,[str(python),"scripts/run_tests.py","--strict"],510),
          ("legacy",checkout/"rumbo",[str(python),"-m","unittest","discover","-s","tests","-v"],450),
          ("wheel",checkout,[str(python),"scripts/verify_installed_wheel.py"],210),
          ("compile",checkout,[str(python),"-m","compileall","-q","rumbo","scripts"],40),
          ("whitespace",checkout,["git","diff","--check"],20)]
    entries=[]
    for label,cwd,argv,limit in plan:
        until=min(limit,deadline-time.time())
        if until<2:
            entries.append(dict(suite=label,command=argv,cwd=str(cwd),status="not_started_cutoff"))
            continue
        log=work/f"{name}-{label}.log"
        capture=dict(suite=label,command=["nice","-n","6",*argv],cwd=str(cwd),start=now(),timeout_seconds=round(until,2),log=f"logs/{log.name}")
        entries.append(capture)
        stamp(output/f"{name}.json",entries)
        before=time.monotonic()
        with log.open("w") as f:
            proc=subprocess.Popen(capture["command"],cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,
                                  start_new_session=True)
            try:
                proc.wait(timeout=until)
                state="complete"
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL)
                    proc.wait()
                state="timed_out"
        body=log.read_text(errors="replace")
        totals=re.findall(r"^Ran (\d+) tests? in ([0-9.]+)s",body,re.M)
        capture.update(status=state,end=now(),wall_seconds=round(time.monotonic()-before,3),exit_code=proc.returncode,
                       completed_test_summaries=[{"tests":int(n),"seconds":float(s)} for n,s in totals],
                       status_lines=[line for line in body.splitlines() if line=="OK" or line.startswith(("OK (","FAILED (","STRICT QA FAILED"))],
                       finished_test_lines=len(re.findall(r"^test_.*? \.\.\. (?:ok|FAIL|ERROR|skipped)",body,re.M)),
                       observed_failures=re.findall(r"^(?:FAIL|ERROR): (.+)$",body,re.M))
        stamp(output/f"{name}.json",entries)
    stamp(output/f"{name}.json",entries)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--checkouts",type=Path,required=True)
    p.add_argument("--python",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--minutes",type=float,default=12)
    a=p.parse_args()
    a.out.mkdir(exist_ok=True,parents=True)
    deadline=time.time()+60*a.minutes
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        pending=[pool.submit(lane,n,(a.checkouts/n).resolve(),a.python.absolute(),a.out.resolve(),deadline) for n in ("base","v2")]
        for job in pending:job.result()
