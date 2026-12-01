import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from replay import Calls, HERE, PIN, canon, checkout, cmd, digest, focused, helpers, keyview, module, ns, score_result, stage, stock, write


class ReadTape:
    """Stock's two interpretations see exactly the same public helper return values."""
    def __init__(self, calls):
        self.calls, self.project = calls, calls.project
        self.entries = []
        self.cursor = None

    def rows(self, *args):
        if self.cursor is None:
            result=self.calls.rows(*args)
            self.entries.append((args,result))
        else:
            recorded_args,result=self.entries[self.cursor]
            assert recorded_args == args
            self.cursor += 1
        return result


def reduced(mode, packet):
    if mode=="stock_rows":
        return {"ids":packet["ids"]}
    return keyview(packet)


def summary(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[(r["suite"],r["surface"],r["arm"])].append(r)
    result={}
    for (suite, surface,arm), group in groups.items():
        metrics=("current_set","extra","missed") if arm=="stock_rows" else ("joint","action","evidence","history","quote_fidelity")
        stats={m:sum(r["score"][m] for r in group) for m in metrics}
        if arm!="stock_rows":
            stats["unsupported_reports"]=[r["case"] for r in group if r["actual"]["action"]=="report" and r["gold"]["action"]!="report"]
            stats["unnecessary_reviews"]=[r["case"] for r in group if r["actual"]["action"]=="review" and r["gold"]["action"]=="report"]
            stats["misses"]=[r["case"] for r in group if not r["score"]["joint"]]
        stats["n"]=len(group)
        stats["cli_calls"]=sum(r["cost"]["cli_calls"] for r in group)
        stats["cli_bytes"]=sum(r["cost"]["cli_output_bytes"] for r in group)
        stats["median_lookup_ms"]=round(statistics.median(r["cost"]["lookup_ns"] for r in group)/1e6,2)
        stats["median_inclusive_ms"]=round(statistics.median(r["cost"]["inclusive_ns"] for r in group)/1e6,2)
        result.setdefault(suite,{}).setdefault(surface,{})[arm]=stats
    return result


def run(repo, sealed, out):
    out.mkdir(parents=True,exist_ok=True)
    suites=(("independent",sealed),("first_set_after_design",HERE/"holdout"),("open_regressions",HERE/"dev"))
    rows, setups, packages = [],[],{}
    with tempfile.TemporaryDirectory(prefix="rumbo-lookup-followup-") as tmp:
        root=Path(tmp)
        programs,runtimes={},{}
        start=ns()
        for arm,patch in (("stock",None),("v1",HERE/"candidate.patch"),("v2",HERE/"followup/candidate.patch")):
            tree=root/arm
            checkout(repo,tree)
            if patch:
                cmd(["git","apply","--check",patch],cwd=tree)
                cmd(["git","apply",patch],cwd=tree)
            programs[arm],packages[arm]=helpers(tree,root/("dist-"+arm))
            if patch:
                runtimes[arm]=module("source_lookup_"+arm,programs[arm]["Claude"])
        build_ns=ns()-start
        with (out/"events.jsonl").open("w",encoding="utf-8") as ev:
            for suite,datadir in suites:
                cases=json.loads((datadir/"cases.json").read_bytes())
                golds={r["id"]:r for r in json.loads((datadir/"gold.json").read_bytes())}
                assert len(golds)==len(cases)
                for index,c in enumerate(cases):
                    project=root/("project-"+str(index))
                    key=c["id"]
                    surfaces=["Claude","Codex"] if index%2==0 else ["Codex","Claude"]
                    setup_surface=surfaces[0]
                    common=Calls(project,programs["stock"][setup_surface],ev,suite+"/"+key,setup_surface,"shared.setup")
                    setup=stage(c,common,True)
                    setups.append({"suite":suite,"case":key,"surface":setup_surface,**setup})
                    path=project/".rumbo/record.json"
                    def state():
                        return (digest(path.read_bytes()),path.stat().st_mtime_ns,digest((project/"turns.jsonl").read_bytes()),
                                tuple(sorted(str(p.relative_to(project)) for p in project.rglob("*"))))
                    before=state()
                    for surface in surfaces:
                        def save(arm,packet,cost,elapsed):
                            physical_cost={**cost,"lookup_ns":elapsed,"inclusive_ns":setup["wall_ns"]+elapsed}
                            grade=score_result("stock_rows" if arm=="stock_rows" else "focused",packet,golds[key],c["record"])
                            rows.append({"suite":suite,"case":key,"surface":surface,"arm":arm,"actual":reduced(arm,packet),
                                         "gold":{k:golds[key][k] for k in ("action","evidence","history")},"score":grade,
                                         "packet":packet,"cost":physical_cost})
                        arms=["v1","v2"] if suite=="independent" else ["v2"]
                        if index%2: arms.reverse()
                        for arm in arms:
                            calls=Calls(project,programs[arm][surface],ev,suite+"/"+key,surface,arm)
                            start=ns()
                            output=focused(c,calls)
                            save(arm,output,calls.costs(),ns()-start)
                        if suite=="independent":
                            calls=Calls(project,programs["stock"][surface],ev,suite+"/"+key,surface,"stock_persistent")
                            tape=ReadTape(calls)
                            start=ns()
                            packet=stock(c,tape,runtimes["v1"],"stock_persistent")
                            first_ns=ns()-start
                            save("stock_persistent_v1",packet,calls.costs(),first_ns)
                            # Second interpretation reuses these exact retrieval calls, including all expansions.
                            tape.cursor=0
                            start=ns()
                            packet=stock(c,tape,runtimes["v2"],"stock_persistent")
                            second_interpret_ns=ns()-start
                            assert tape.cursor==len(tape.entries)
                            save("stock_persistent_v2",packet,calls.costs(),calls.elapsed+second_interpret_ns)
                            # A separately metered default lookup records the unchanged one-query display.
                            calls=Calls(project,programs["stock"][surface],ev,suite+"/"+key,surface,"stock_rows")
                            start=ns()
                            raw=stock(c,calls,runtimes["v1"],"stock_rows")
                            save("stock_rows",raw,calls.costs(),ns()-start)
                        assert before==state()
                    shutil.rmtree(project)
        for suite,folder in suites:
            for c in json.loads((folder/"cases.json").read_bytes()):
                for arm in {r["arm"] for r in rows if r["suite"]==suite}:
                    pair=[r for r in rows if r["suite"]==suite and r["case"]==c["id"] and r["arm"]==arm]
                    assert len(pair)==2 and canon(pair[0]["packet"])==canon(pair[1]["packet"]), (suite,c["id"],arm)
        write(out/"observations.json",rows)
        write(out/"setup.json",setups)
        result=summary(rows)
        write(out/"summary.json",{"pinned_main":PIN,"unchanged_inputs":True,"parity":True,
              "variant_hashes":{a:digest(p.read_bytes()) for a,p in (("v1",HERE/"candidate.patch"),("v2",HERE/"followup/candidate.patch"))},
              "data_files":{suite:{f:digest((folder/f).read_bytes()) for f in ("cases.json","gold.json")} for suite,folder in suites},
              "packages":packages,"checkout_patch_build_ns":build_ns,"results":result})
        print(json.dumps({suite:d["Claude"] for suite,d in result.items()},indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description="Replay the second frozen source-quote policy on real stock and patched helpers.")
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.repo.resolve(),a.data.resolve(),a.out.resolve())
