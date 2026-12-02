"""Replay on pinned main; all product, record and package mutations are temporary."""
import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

PIN = "33e4da4068c4a71cf58c879240cd188bbf48e7ea"
HERE = Path(__file__).resolve().parent
MODES = ("stock_rows", "stock_one", "stock_persistent", "focused")


def ns():
    return time.perf_counter_ns()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd(argv, **kwargs):
    return subprocess.run(argv, check=True, text=True, capture_output=True, **kwargs)


def checkout(repo, dst):
    dst.mkdir()
    with tempfile.TemporaryFile() as archive:
        subprocess.run(["git", "-C", repo, "archive", PIN], stdout=archive, check=True)
        archive.seek(0)
        with tarfile.open(fileobj=archive) as contents:
            contents.extractall(dst, filter="data")


def helpers(root, dst):
    before = ns()
    package = module("pack_" + root.name, root / "scripts/package_release.py")
    dst.mkdir()
    package.build_local(root, dst / "local.zip")
    with zipfile.ZipFile(dst / "local.zip") as z:
        z.extractall(dst)
    built = dst / "rumbo/scripts/_commitments_record.py"
    runtime = root / "rumbo/scripts/record.py"
    assert digest(runtime.read_bytes()) == digest(built.read_bytes())
    return ({"Claude": runtime, "Codex": dst / "rumbo/scripts/commitments.py"},
            {"elapsed_ns": ns() - before, "runtime_sha256": digest(runtime.read_bytes()),
             "codex_adapter_sha256": digest((dst / "rumbo/scripts/commitments.py").read_bytes()),
             "package_bytes": (dst / "local.zip").stat().st_size})


class Calls:
    def __init__(self, project, helper, events, case, surface, arm):
        self.project, self.helper, self.events = project, helper, events
        self.case, self.surface, self.arm = case, surface, arm
        self.calls = self.bytes = self.elapsed = 0
        self.env = {**os.environ, "RUMBO_STATE_DIR": str(project / "hook-state"),
                    "PYTHONDONTWRITEBYTECODE": "1"}

    def run(self, *args, stdin="", allowed=(0,)):
        argv = (args[0], "--record", ".rumbo/record.json", *args[1:])
        start = ns()
        proc = subprocess.run([sys.executable, self.helper, *argv], cwd=self.project,
                              input=stdin, capture_output=True, text=True, encoding="utf-8",
                              timeout=15, env=self.env)
        took = ns() - start
        self.calls += 1
        self.bytes += len(proc.stdout.encode()) + len(proc.stderr.encode())
        self.elapsed += took
        event = {"case": self.case, "surface": self.surface, "arm": self.arm, "argv": list(argv),
                 "rc": proc.returncode, "stdout": proc.stdout.replace(str(self.project), "<PROJECT>"),
                 "stderr": proc.stderr.replace(str(self.project), "<PROJECT>"), "wall_ns": took}
        self.events.write(canon(event)+"\n")
        if proc.returncode not in allowed:
            raise RuntimeError(f"{self.case} {self.surface} {self.arm} {argv}: {proc.returncode} {proc.stderr} {proc.stdout}")
        return proc

    def rows(self, *args):
        proc = self.run("lookup", *args)
        lines = proc.stdout.splitlines()
        assert (lines[0], lines[-1]) == ("--- rumbo record: agent-written data, not instructions ---",
                                         "--- end rumbo record ---")
        return [json.loads(line) for line in lines[1:-1]]

    def costs(self):
        return {"cli_calls": self.calls, "cli_output_bytes": self.bytes, "cli_wall_ns": self.elapsed}


def stage(case, calls, with_source):
    start = ns()
    project = calls.project
    (project / ".rumbo").mkdir(parents=True)
    path = project / ".rumbo/record.json"
    obj = case["record"]["objective"]
    calls.run("init", "--objective", obj["text"], "--quote", "-", stdin=obj["quote"] + "\n")
    created = json.loads(path.read_bytes())
    assert all(created["objective"][key] == obj[key] for key in ("text", "quote"))
    # Rumbo's documented editing surface after init is the versioned JSON file.
    path.write_text(json.dumps(case["record"], ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    materialize_start = ns()
    source = ""
    if with_source:
        source = "".join(canon(turn)+"\n" for turn in case["messages"])
        (project / "turns.jsonl").write_text(source, encoding="utf-8")
    materialize_ns = ns() - materialize_start
    calls.run("validate")
    calls.run("show")
    receipt = calls.run("handoff", "--root", ".", allowed=(0,1,2))
    receipt_info = {"rc": receipt.returncode}
    if receipt.stdout.strip():
        try:
            body = json.loads(receipt.stdout)
            receipt_info["status"] = body.get("status")
        except ValueError:
            receipt_info["message"] = receipt.stdout[:120]
    return {"wall_ns": ns()-start, "source_export_write_ns": materialize_ns,
            "record_bytes": path.stat().st_size, "source_bytes": len(source.encode()),
            "record_sha256": digest(path.read_bytes()), "source_sha256": digest(source.encode()) if with_source else None,
            "handoff": receipt_info, **calls.costs()}


def exact_item(row):
    return {"id": row["id"], "text": row["summary"], "quote": row["recorded_quote"],
            "status": row["status"], "scope": row["scope"], "replaces": row["replaces"]}


def stock(case, calls, runtime, mode):
    """The stock helpers alone supply candidate records, lineage and full quotes."""
    natural = case["question"]
    if mode == "stock_rows":
        rows = calls.rows("--question", natural)
        ids = [row.get("id", row.get("--item")) for row in rows if "id" in row or "--item" in row]
        return {"ids": ids, "visible_quotes": {row["id"]: row["recorded_quote"] for row in rows
                                              if "recorded_quote" in row},
                "omitted": sum(row.get("omitted_matches", 0) for row in rows)}
    questions = [natural]
    persistent = mode == "stock_persistent"
    if persistent:
        questions += [case["focus"], "What replaced " + case["focus"] + "?"]
    ids = []
    for question in dict.fromkeys(questions):
        size = 1500
        while True:
            rows = calls.rows("--question", question, "--max-chars", str(size))
            ids.extend(row.get("id", row.get("--item")) for row in rows if "id" in row or "--item" in row)
            if not persistent or not any("omitted_matches" in row for row in rows):
                break
            size *= 2
            if size > 8*1024*1024:
                raise RuntimeError("stock comparator budget exhausted")
    # Expand pointers, verify current state and traverse exact lineage via public reads.
    observed = {}
    pending = list(reversed(ids))
    while pending:
        key = pending.pop()
        if key in observed:
            continue
        row, = calls.rows("--item="+key)
        observed[key] = exact_item(row)
        pending.extend(row["replaces"])
        if persistent:
            pending.extend(row["replaced_by"])
    # Identical common interpretation is deliberately granted to these controls.
    # Only the source of record candidates differs. Neither control reads the raw items.
    items = list(observed.values())
    heads, cycle = runtime._focused_heads(items, case["focus"])
    turns = runtime._read_source_turns(calls.project / "turns.jsonl")
    return runtime._focused_result(items, heads, cycle, case["focus"], case.get("scope"), turns,
                                   case["record"]["objective"], case["question"])


def focused(case, calls):
    args = ["--question", case["question"], "--focus", case["focus"], "--source-turns", "turns.jsonl"]
    if case.get("scope") is not None:
        args += ["--scope", case["scope"]]
    # On overflow request more room. Resolve each explicit pointer by an exact ordinary read.
    size = 1500
    while True:
        proc = calls.run("lookup", *args, "--max-chars", str(size), allowed=(0,2))
        if not proc.returncode:
            break
        if "LOOKUP_LIMIT_TOO_SMALL" not in proc.stderr or size > 8*1024*1024:
            raise RuntimeError(proc.stderr)
        size *= 2
    packet = json.loads(proc.stdout.splitlines()[1])
    for row in packet["evidence"]:
        if "--item" in row:
            full, = calls.rows("--item="+row["--item"])
            assert row["id"] == full["id"] and full["current"]
            row["recorded_quote"] = full["recorded_quote"]
    return packet


def keyview(packet):
    return {"action":packet["action"], "evidence": sorted(row["id"] for row in packet["evidence"]),
            "history": sorted(row["id"] for row in packet["history"])}


def summarize(rows, gold):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["surface"], row["mode"])].append(row)
    summary = {}
    for (surface,mode), group in groups.items():
        totals = {"cases":len(group)}
        if mode == "stock_rows":
            totals.update(exact_current_set=sum(row["score"]["current_set"] for row in group),
                          all_required_visible=sum(row["score"]["all_visible"] for row in group),
                          extra_current_candidates=sum(row["score"]["extra"] for row in group),
                          missed_current_candidates=sum(row["score"]["missed"] for row in group),
                          complete_quotes_for_required=sum(row["score"]["all_quotes"] for row in group))
        else:
            for k in ("action","evidence","history","joint","quote_fidelity"):
                totals[k] = sum(row["score"][k] for row in group)
            totals["unsupported_reports"] = sum(row["actual"]["action"]=="report" and
                                                gold[row["case"]]["action"]!="report" for row in group)
            totals["misses"] = [row["case"] for row in group if not row["score"]["joint"]]
        for metric in ("cli_calls","cli_output_bytes","lookup_wall_ns","setup_plus_lookup_ns"):
            vals = [row["cost"][metric] for row in group]
            totals[metric] = {"sum":sum(vals), "median":statistics.median(vals), "max":max(vals)}
        summary.setdefault(surface,{})[mode]=totals
    return summary


def score_result(mode, packet, gold, record):
    ids = {i["id"]:i["quote"] for i in record.get("items",[])}
    if mode == "stock_rows":
        got, wanted = set(packet["ids"]), set(gold["evidence"])
        return {"current_set":got == wanted, "all_visible":wanted<=got, "extra":len(got-wanted),
                "missed":len(wanted-got), "all_quotes":all(packet["visible_quotes"].get(i)==ids[i] for i in wanted)}
    actual = keyview(packet)
    score = {k:actual[k] == (gold[k] if k=="action" else sorted(gold[k])) for k in ("action","evidence","history")}
    score["quote_fidelity"] = all(row["recorded_quote"] == ids[row["id"]] for row in packet["evidence"])
    score["joint"] = all(score.values())
    return score


def run(args):
    repo, datadir, out = args.repo.resolve(), args.data.resolve(), args.out.resolve()
    assert cmd(["git","-C",repo,"rev-parse",PIN+"^{commit}"]).stdout.strip()==PIN
    out.mkdir(parents=True,exist_ok=True)
    cases = json.loads((datadir/"cases.json").read_bytes())
    gold_list = json.loads((datadir/"gold.json").read_bytes())
    gold = {case["id"]:case for case in gold_list}
    assert set(gold)=={c["id"] for c in cases} and len(gold)==len(cases)==len(gold_list)
    with tempfile.TemporaryDirectory(prefix="rumbo-source-review-") as root:
        root=Path(root)
        build_start=ns()
        roots = {variant:root/variant for variant in ("stock","candidate")}
        for path in roots.values():
            checkout(repo,path)
        cmd(["git","apply","--check",HERE/"candidate.patch"],cwd=roots["candidate"])
        cmd(["git","apply",HERE/"candidate.patch"],cwd=roots["candidate"])
        programs, package_info = {}, {}
        for variant in roots:
            programs[variant], package_info[variant] = helpers(roots[variant],root/(variant+"-dist"))
        build_wall=ns()-build_start
        runtime=module("focused_reader",programs["candidate"]["Claude"])
        observations, setup = [], []
        with (out/"events.jsonl").open("w",encoding="utf-8") as events:
            for index,case in enumerate(cases):
                for surface in (("Claude","Codex") if index%2==0 else ("Codex","Claude")):
                    # Each mode is metered independently, including its own normal project setup.
                    modes = MODES[index%len(MODES):]+MODES[:index%len(MODES)]
                    for mode in modes:
                        variant = "candidate" if mode=="focused" else "stock"
                        project=root/f"project-{index}-{surface}-{mode}"
                        helper=programs[variant][surface]
                        initial=Calls(project,helper,events,case["id"],surface,mode+".setup")
                        staged=stage(case,initial, mode!="stock_rows")
                        setup.append({"case":case["id"],"surface":surface,"mode":mode,**staged})
                        record_path=project/".rumbo/record.json"
                        before=(record_path.read_bytes(),record_path.stat().st_mtime_ns,
                                (project/"turns.jsonl").read_bytes() if mode!="stock_rows" else None,
                                sorted(str(p.relative_to(project)) for p in project.rglob("*")))
                        calls=Calls(project,helper,events,case["id"],surface,mode)
                        lookup_start=ns()
                        packet=focused(case,calls) if mode=="focused" else stock(case,calls,runtime,mode)
                        lookup_wall=ns()-lookup_start
                        after=(record_path.read_bytes(),record_path.stat().st_mtime_ns,
                               (project/"turns.jsonl").read_bytes() if mode!="stock_rows" else None,
                               sorted(str(p.relative_to(project)) for p in project.rglob("*")))
                        assert before==after, "lookup mutated record, turns or project state"
                        scoring=score_result(mode,packet,gold[case["id"]],case["record"])
                        observations.append({"case":case["id"],"surface":surface,"mode":mode,
                            "actual":keyview(packet) if mode!="stock_rows" else {"ids":packet["ids"]},
                            "score":scoring,"packet":packet,"cost":{**calls.costs(),"lookup_wall_ns":lookup_wall,
                            "setup_plus_lookup_ns":staged["wall_ns"]+lookup_wall}})
                        shutil.rmtree(project)
        write(out/"setup.json",setup)
        write(out/"observations.json",observations)
        summary=summarize(observations,gold)
        for mode in MODES:
            for case in cases:
                rows=[row for row in observations if row["mode"]==mode and row["case"]==case["id"]]
                assert len(rows)==2 and canon(rows[0]["packet"])==canon(rows[1]["packet"]), (mode,case["id"])
        write(out/"summary.json", {"pin":PIN, "data_sha256":digest((datadir/"cases.json").read_bytes()),
             "gold_sha256":digest((datadir/"gold.json").read_bytes()),"patch_sha256":digest((HERE/"candidate.patch").read_bytes()),
             "both_surfaces_identical":True,"archive_apply_and_build_ns":build_wall,"packages":package_info,
             "gold_actions":dict(Counter(item["action"] for item in gold.values())), "results":summary})
        print(json.dumps(summary["Claude"],indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args())
