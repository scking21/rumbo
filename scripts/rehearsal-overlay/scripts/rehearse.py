#!/usr/bin/env python3
"""Read two explicit synthetic/reviewed manifests. Never launch a job or modify a project."""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import deque
from pathlib import Path

LIMIT = 262144
class Invalid(ValueError):
    """Malformed evidence inputs do not yield advice."""

def require(condition, reason):
    if not condition:
        raise Invalid(reason)

def pairs(items):
    d={}
    for k,v in items:
        require(k not in d, "duplicate JSON key")
        d[k]=v
    return d

def load(path):
    # Read one bounded regular file. Inputs are paths the operator selected; never follow paths in manifests.
    require(path.is_file(), "input not a regular file")
    with path.open("rb") as f:
        data=f.read(LIMIT+1)
    require(len(data)<=LIMIT,"input too large")
    return json.loads(data.decode("utf-8"),object_pairs_hook=pairs)

def fields(obj, keys):
    require(isinstance(obj,dict) and set(obj)==set(keys.split()),"unexpected or missing fields")

def label(x):
    require(isinstance(x,str) and 0<len(x)<=160 and x==x.strip() and x.isprintable(),"invalid label")
    return x

def labels(xs):
    require(isinstance(xs,list),"expected list")
    result=sorted(label(x) for x in xs)
    require(len(set(result))==len(result),"duplicate label")
    return result

def table(d):
    require(isinstance(d,dict),"expected map")
    for k in d:
        label(k)
    return d

def evidence_references(row):
    if "evidence" not in row:
        return None,"absent"
    refs=row["evidence"]
    if not isinstance(refs,list):
        return None,"not-list"
    try:
        values=sorted(label(v) for v in refs)
    except Invalid:
        return None,"invalid-reference"
    if len(set(values))!=len(values):
        return None,"duplicate-reference"
    if not values and row["state"]=="verified":
        return None,"required-for-verified"
    return values,None

def handoff_packet(obj,side,diagnostics):
    fields(obj,"project revision target location operator excluded outcomes")
    top={k:label(obj[k]) for k in ("project","revision","target","location","operator")}
    top["excluded"]=labels(obj["excluded"])
    require(isinstance(obj["outcomes"],list) and obj["outcomes"],"no outcomes")
    rows={}
    for r in obj["outcomes"]:
        # Evidence errors are recoverable *for diagnostics*, not acceptance. Other unknown fields stay strict.
        require(isinstance(r,dict) and (set(r)-{"evidence"})=={"id","state","owner","next"},
                "unexpected or missing outcome fields")
        i=label(r["id"]);require(i not in rows,"duplicate outcome")
        row={k:label(r[k]) for k in ("state","owner","next")}
        require(row["state"] in {"verified","blocked","open","unrun"},"unknown state")
        row["evidence"],problem=evidence_references(r)
        if problem:
            diagnostics.append({"side":side,"outcome":i,"field":"evidence","code":problem})
        rows[i]=row
    top["outcomes"]=rows
    return top

def handoff(a,b):
    diagnostics=[]
    a,b=handoff_packet(a,"coordinator",diagnostics),handoff_packet(b,"receiver",diagnostics)
    differences=[{"field":k} for k in sorted(set(a)-{"outcomes"}) if a[k]!=b[k]]
    same_context=not differences
    invalid_ids={d["outcome"] for d in diagnostics}
    for i in sorted(a["outcomes"].keys() | b["outcomes"].keys()):
        if i not in a["outcomes"] or i not in b["outcomes"]:
            differences.append({"outcome":i,"field":"unexpected" if i not in a["outcomes"] else "missing"})
        else:
            for k in sorted(a["outcomes"][i]):
                if k=="evidence" and i in invalid_ids:
                    continue
                if a["outcomes"][i][k]!=b["outcomes"][i][k]:
                    differences.append({"outcome":i,"field":k})
    if diagnostics:
        matching=sorted(i for i in a["outcomes"].keys() & b["outcomes"].keys()
                        if i not in invalid_ids and a["outcomes"][i]==b["outcomes"][i]) if same_context else []
        # Even identical errors on both sides cannot verify a row.
        return 2,{"status":"invalid","diagnostics":sorted(diagnostics,key=lambda d:(d["outcome"],d["side"],d["code"])),
                  "matching_declared_outcomes":matching,"origin_verification":"not-verified","differences":differences}
    return int(bool(differences)),{"status":"readback-differs" if differences else "readback-matches",
                                 "differences":differences,"origin_verification":"not-verified"}

def assets(d):
    return {k:label(v) for k,v in table(d).items()}

def recheck(a,b):
    fields(a,"project basis assets derives checks");fields(b,"project basis assets")
    for k in ("project","basis"):
        require(label(a[k])==label(b[k]),"project/plan basis mismatch")
    old,new=assets(a["assets"]),assets(b["assets"])
    require(old and a["checks"],"empty original basis/check map")
    children={k:set() for k in old}; indegree=dict.fromkeys(old,0)
    for out,inputs in table(a["derives"]).items():
        ds=labels(inputs)
        require(out in old and ds and set(ds)<=old.keys(),"unknown or empty derivation")
        for dep in ds:
            children[dep].add(out);indegree[out]+=1
    queue=deque(k for k in old if not indegree[k]); ordered=[]
    while queue:
        v=queue.popleft();ordered.append(v)
        for w in children[v]:
            indegree[w]-=1
            if not indegree[w]:
                queue.append(w)
    require(len(ordered)==len(old),"cyclic derivation")
    checks={}
    for k,v in table(a["checks"]).items():
        ds=set(labels(v))
        require(ds and ds<=old.keys(),"unknown or empty check basis")
        checks[k]=ds
    changed={k for k in old.keys() | new.keys() if old.get(k)!=new.get(k)}
    affected=changed & old.keys()
    for k in ordered:
        if k in affected:
            affected.update(children[k])
    rechecks=sorted(k for k,deps in checks.items() if deps & affected)
    covered=set.union(*checks.values())
    for k in reversed(ordered):
        if children[k] & covered:
            covered.add(k)
    unmapped=changed-covered
    return int(bool(unmapped)),{"status":"mapping-required" if unmapped else "review-plan",
                               "coverage_verification":"not-verified",
                               "receipt_reconciliation":"check-current-accepted-evidence-first","authorized_starts":[],
                               "reuse_decision":"hold-unmapped" if unmapped else "hold-unverified-coverage",
                               "changed":sorted(changed),"unmapped":sorted(unmapped),"recheck":rechecks,
                               "unchanged_declared_basis":[] if unmapped else sorted(checks.keys()-set(rechecks))}

def git_read(repo, *args):
    # This is an offline commit-tree reader, including in partial clones. Never honor remote helpers.
    env={**os.environ,"GIT_ALLOW_PROTOCOL":"","GIT_TERMINAL_PROMPT":"0","GIT_NO_LAZY_FETCH":"1"}
    for name in ("GIT_DIR","GIT_WORK_TREE","GIT_INDEX_FILE","GIT_OBJECT_DIRECTORY",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES","GIT_COMMON_DIR","GIT_NAMESPACE"):
        env.pop(name,None)
    cmd=["git","--no-replace-objects","--literal-pathspecs","-C",str(repo),*args]
    with subprocess.Popen(cmd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        data=proc.stdout.read(LIMIT+1)
        if len(data)>LIMIT:
            proc.kill()
            raise Invalid("Git inventory limit exceeded; no partial output")
        require(proc.wait()==0,"could not read requested local Git object")
    return data

def inventory(repo,commit,scope,project,basis):
    label(project);label(basis);label(scope)
    require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})",commit),"supply a full lowercase commit object ID")
    # Restrict selectors to one explicit literal subtree or file, never a wildcard or repository root.
    require(all(part not in ("",".","..") for part in scope.split("/")) and
            all(c not in scope for c in "*?[]:\\"),"expected explicit repository-relative subtree or file")
    require(repo.resolve()==Path(git_read(repo,"rev-parse","--show-toplevel").decode().strip()).resolve(),
            "use the selected worktree root")
    require(git_read(repo,"cat-file","-t",commit)==b"commit\n","expected a commit, not another object")
    raw=git_read(repo,"ls-tree","-r","-z","--full-tree",commit,"--",scope)
    require(raw.endswith(b"\0"),"scope absent or empty in requested commit; no inventory")
    captured={}
    for entry in raw[:-1].split(b"\0"):
        meta,path=entry.split(b"\t",1)
        key=label(path.decode("utf-8"));mode,kind,oid=meta.decode("ascii").split(" ")
        require(key==scope or key.startswith(scope+"/"),"outside explicit scope")
        require(key not in captured,"ambiguous Git path")
        require((mode,kind) in {("100644","blob"),("100755","blob"),("120000","blob"),("160000","commit")},
                "unrecognized Git object mode or type")
        captured[key]=mode+":"+kind+":"+oid
    result={"project":project,"basis":basis,"assets":captured}
    require(len(json.dumps(result).encode())<=LIMIT,"manifest too large; no partial output")
    # Keep provenance separate from recheck's input schema. No filename/body is executed or uploaded.
    print(json.dumps({"commit":commit,"scope":scope,"entries":len(captured),
                      "surface":"committed-Git-objects-only","coverage_verification":"not-verified"}),file=sys.stderr)
    return 0,result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest="mode",required=True)
    for name in ("handoff","recheck"):
        cmd=commands.add_parser(name);cmd.add_argument("trusted",type=Path);cmd.add_argument("observed",type=Path)
    cmd=commands.add_parser("inventory",help="capture one committed Git subtree on disk; outputs manifest on stdout")
    cmd.add_argument("repo",type=Path);cmd.add_argument("commit");cmd.add_argument("scope")
    cmd.add_argument("project");cmd.add_argument("basis")
    args=p.parse_args()
    try:
        if args.mode=="inventory":
            code,result=inventory(args.repo,args.commit,args.scope,args.project,args.basis)
        else:
            if args.mode=="handoff":
                require(not args.trusted.samefile(args.observed),"identical file is not a receiver readback")
            code,result={"handoff":handoff,"recheck":recheck}[args.mode](load(args.trusted),load(args.observed))
    except Invalid as e:
        code,result=2,{"status":"invalid","reason":str(e)}
    except (OSError,ValueError,RecursionError):
        code,result=2,{"status":"invalid","reason":"unreadable input or invalid JSON"}
    print(json.dumps(result,sort_keys=True))
    return code

if __name__=="__main__":
    sys.exit(main())
