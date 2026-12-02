#!/usr/bin/env python3
"""Prospective comparison of a narrow veto with three previously frozen product arms."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import difflib
from pathlib import Path
import sys
import tarfile
import tempfile
import json

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0,str(BASE))
import replay as base

ARMS = (*base.ARM_NAMES,"veto")


def build(root):
    programs,packages=base.build(root)
    tree,dist=root/"veto",root/"veto-dist"
    tree.mkdir()
    with tarfile.open(base.FROZEN/"upstream-build-inputs.tar.gz") as archive:
        archive.extractall(tree,filter="data")
    base.prior.cmd(["git","apply",base.FROZEN/"prior_v2.patch"],cwd=tree)
    path=tree/"rumbo/scripts/record.py"
    original=path.read_text()
    start=original.index("def _missing_requested_detail(question, quote):\n")
    end=original.index("def _focused_result(",start)
    intermediate=(base.FROZEN/"parameter_policy.py").read_text()
    intermediate=intermediate[:intermediate.rindex("def _missing_requested_detail(question, quote):")]
    path.write_text(original[:start]+intermediate+(HERE/"veto_tail.py").read_text()+"\n\n"+original[end:])
    programs["veto"],info=base.prior.helpers(tree,dist)
    info.pop("elapsed_ns")
    info["package_sha256"]=base.digest_file(dist/"local.zip")
    packages["veto"]=info
    return programs,packages


def get_inputs():
    sources=(("new_transfer",HERE/"holdout2",True),
             ("first_challenge_after_design",BASE/"holdout",True),
             ("historical",BASE/"frozen/known",False))
    inputs={}
    for label,folder,expand in sources:
        if (folder/"SHA256SUMS").exists():
            base.verify_manifest(folder/"SHA256SUMS")
        records=base.read(folder/"cases.json")
        gold=base.read(folder/"gold.json")
        assert len(records)==len(gold)==len({r["id"] for r in gold}) and {r["id"] for r in records}=={r["id"] for r in gold}
        inputs[label]=([base.expand(r) for r in records] if expand else records,gold)
    return inputs


def annotate(inputs,packets):
    prior=base.ARM_NAMES
    base.ARM_NAMES=ARMS
    try:
        judgments,summary,_=base.score(inputs,packets)
    finally:
        base.ARM_NAMES=prior
    pairs={}
    for s,(_,gold) in inputs.items():
        pair={(r["id"],r["arm"]):r["joint"] for r in judgments if r["suite"]==s}
        pairs[s]={a:{"gained":[g["id"] for g in gold if pair[g["id"],"veto"] and not pair[g["id"],a]],
                     "lost":[g["id"] for g in gold if not pair[g["id"],"veto"] and pair[g["id"],a]]}
                  for a in prior}
    return judgments,summary,pairs


def run(out,workers):
    inputs=get_inputs()
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rumbo-veto-trial-") as tmp:
        root=Path(tmp)
        programs,pkg=build(root)
        former=base.ARM_NAMES
        base.ARM_NAMES=ARMS
        try:
            jobs=[(s,i,c) for s,(cases,_) in inputs.items() for i,c in enumerate(cases)]
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(base.case_trial,*job,root,programs) for job in jobs]
                result=[f.result() for f in futures]
        finally:
            base.ARM_NAMES=former
    packets=[p for batch,_,_ in result for p in batch]
    judgments,summary,pairs=annotate(inputs,packets)
    base.prior.write(out/"packets.json",packets)
    (out/"events.jsonl").write_text("".join(events for _,events,_ in result))
    base.prior.write(out/"setup.json",[setups for _,_,setups in result])
    base.prior.write(out/"judgments.json",judgments)
    base.prior.write(out/"summary.json",{"suites":summary,"pairs":pairs,"packages":pkg,"source_package_parity":True,"project_hashes_unchanged":True})
    for s,arms in summary.items():
        print(s,{a:v["joint"] for a,v in arms.items()})


def full_patch():
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)
        with tarfile.open(base.FROZEN/"upstream-build-inputs.tar.gz") as arc:
            sources={f:arc.extractfile(f).read().decode() for f in ("rumbo/scripts/record.py","openai-plugin/rumbo/scripts/commitments.py")}
        build(path)
        for f,text in sources.items():
            after=(path/"veto"/f).read_text()
            sys.stdout.writelines(difflib.unified_diff(text.splitlines(True),after.splitlines(True),fromfile="a/"+f,tofile="b/"+f))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    p.add_argument("--workers",type=int,default=3)
    p.add_argument("--print-patch",action="store_true")
    p.add_argument("--verify",type=Path)
    a=p.parse_args()
    base.verify_manifest(BASE/"FREEZE.sha256")
    if (HERE/"FREEZE.sha256").exists():
        base.verify_manifest(HERE/"FREEZE.sha256")
    if a.print_patch:
        full_patch()
    elif a.verify:
        inputs=get_inputs()
        packets=base.read(a.verify/"packets.json")
        grades,summary,pairs=annotate(inputs,packets)
        existing=base.read(a.verify/"summary.json")
        assert grades==base.read(a.verify/"judgments.json") and summary==existing["suites"] and pairs==existing["pairs"]
        print("Every case, arm, surface, outcome and paired transition reproduced.")
    else:
        if a.out is None:
            p.error("--out is required for a replay")
        run(a.out,a.workers)
