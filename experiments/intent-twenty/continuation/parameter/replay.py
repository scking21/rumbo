#!/usr/bin/env python3
"""Rebuild three research helpers and run actual source and packaged CLIs offline."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "frozen"
sys.path.insert(0, str(FROZEN))
import prior_harness as prior

ARM_NAMES = ("v2", "broad", "parameter")
SURFACES = ("Claude", "Codex")


def read(path):
    return json.loads(path.read_bytes())


def digest_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_manifest(path):
    for line in path.read_text().splitlines():
        expected, relative = line.split("  ", 1)
        actual = digest_file(path.parent / relative)
        if expected != actual:
            raise ValueError(f"{relative}: expected {expected}, found {actual}")


def build(root):
    programs, package_info = {}, {}
    for arm in ARM_NAMES:
        tree, dist = root / arm, root / (arm + "-dist")
        tree.mkdir()
        with tarfile.open(FROZEN / "upstream-build-inputs.tar.gz", "r:gz") as archive:
            archive.extractall(tree, filter="data")
        prior.cmd(["git", "apply", "--check", FROZEN / "prior_v2.patch"], cwd=tree)
        prior.cmd(["git", "apply", FROZEN / "prior_v2.patch"], cwd=tree)
        if arm != "v2":
            runtime = tree / "rumbo/scripts/record.py"
            text = runtime.read_text()
            start = text.index("def _missing_requested_detail(question, quote):\n")
            end = text.index("def _focused_result(", start)
            fragment = (FROZEN / (arm + "_policy.py")).read_text()
            runtime.write_text(text[:start] + fragment + "\n\n" + text[end:])
        programs[arm], details = prior.helpers(tree, dist)
        details.pop("elapsed_ns")
        details["package_sha256"] = digest_file(dist / "local.zip")
        package_info[arm] = details
    return programs, package_info


def expand(case):
    objective = {"text": "Review the saved instruction.", "quote": "Review the saved instruction."}
    items = [{**item, "status": "authorized"} for item in case["items"]]
    return {"id": case["id"], "focus": case["focus"], "question": case["question"],
            "record": {"version": 1, "objective": objective, "items": items, "checks": []},
            "messages": case["turns"]}


def identity(project):
    return [(str(path.relative_to(project)), digest_file(path), path.stat().st_mtime_ns)
            for path in sorted(project.rglob("*")) if path.is_file()]


def case_trial(suite, index, case, root, programs):
    project = root / f"{suite}-{index}"
    ev = io.StringIO()
    def calls(surface, arm, label=None):
        return prior.Calls(project, programs[arm][surface], ev, suite + "/" + case["id"], surface, label or arm)
    order = SURFACES if index % 2 == 0 else SURFACES[::-1]
    setup = prior.stage(case, calls(order[0], "v2", "setup"), True)
    before = identity(project)
    rows = []
    arms = ARM_NAMES[index % 3:] + ARM_NAMES[:index % 3]
    for arm in arms:
        packets = []
        for surface in order:
            p = calls(surface, arm)
            packet = prior.focused(case, p)
            rows.append({"suite": suite, "case": case["id"], "arm": arm, "surface": surface,
                         "packet": packet, "cost": p.costs()})
            packets.append(packet)
        assert packets[0] == packets[1], f"surface disagreement: {suite}/{case['id']}/{arm}"
    assert before == identity(project), f"lookup mutated {suite}/{case['id']}"
    return rows, ev.getvalue(), {"suite": suite, "case": case["id"], **setup}


def load_inputs(data, known=True):
    results = {"hidden": ([expand(c) for c in read(data / "cases.json")], read(data / "gold.json"))}
    if known:
        results["known"] = (read(FROZEN / "known/cases.json"), read(FROZEN / "known/gold.json"))
    for suite, (cases, answers) in results.items():
        if len(cases) != len(answers) or len({c["id"] for c in cases}) != len(cases) or {c["id"] for c in cases} != {g["id"] for g in answers}:
            raise ValueError(f"unmatched or duplicate cases in {suite}")
    return results


def score(inputs, rows):
    cases = {(suite, c["id"]): c for suite, (items, _) in inputs.items() for c in items}
    gold = {(suite, g["id"]): g for suite, (_, keys) in inputs.items() for g in keys}
    expected = {(s, k, a, surface) for s, k in cases for a in ARM_NAMES for surface in SURFACES}
    seen = set()
    annotated, summary, paired = [], {}, {}
    for row in rows:
        key = (row["suite"], row["case"])
        marker = (*key, row["arm"], row["surface"])
        if marker in seen:
            raise ValueError(f"duplicate output: {marker}")
        seen.add(marker)
        if row["surface"] != "Claude":
            continue
        packet, case, answer = row["packet"], cases[key], gold[key]
        # The prior's four-part joint endpoint is carried forward unchanged.
        grade = prior.score_result("focused", packet, answer, case["record"])
        attested = all(0 < line <= len(case["messages"]) and
                       case["messages"][line-1] == {"role": "user", "content": evidence["recorded_quote"]}
                       for evidence in packet["evidence"] for line in evidence["user_lines"])
        direct_attested = (packet["action"] != "report" or
                           bool(packet["evidence"]) and all(e["user_lines"] for e in packet["evidence"]) and attested)
        annotated.append({"suite":key[0], "id":key[1], "arm":row["arm"], "joint":grade["joint"],
                          "score":grade, "gold":answer["action"], "actual":packet["action"],
                          "expected_ids":answer["evidence"], "found_ids":[e["id"] for e in packet["evidence"]],
                          "reasons":packet["reasons"], "family":answer.get("family", "prior"),
                          "line_fidelity":attested, "direct_attested":direct_attested})
    if seen != expected:
        raise ValueError(f"missing/extra outputs: {seen ^ expected}")
    by_marker = {(r["suite"],r["case"],r["arm"],r["surface"]): r["packet"] for r in rows}
    for s,k in cases:
        for a in ARM_NAMES:
            assert by_marker[s,k,a,"Claude"] == by_marker[s,k,a,"Codex"]
    for suite, (_, gold_rows) in inputs.items():
        summary[suite] = {}
        for arm in ARM_NAMES:
            group = [r for r in annotated if r["suite"] == suite and r["arm"] == arm]
            stats = {"n": len(group), "gold":dict(sorted(Counter(g["action"] for g in gold_rows).items())),
                     "joint":sum(r["joint"] for r in group),
                     "action":sum(r["score"]["action"] for r in group),
                     "exact_evidence":sum(r["score"]["evidence"] for r in group),
                     "exact_history":sum(r["score"]["history"] for r in group),
                     "faithful_quotes":sum(r["score"]["quote_fidelity"] for r in group),
                     "all_reported_lines_faithful":all(r["line_fidelity"] and r["direct_attested"] for r in group),
                     "supported_reports":sum(r["actual"] == r["gold"] == "report" for r in group),
                     "unsupported_reports":[r["id"] for r in group if r["actual"] == "report" and r["gold"] != "report"],
                     "unnecessary_reviews":[r["id"] for r in group if r["actual"] == "review" and r["gold"] == "report"],
                     "misses":[r["id"] for r in group if not r["joint"]],
                     "matrix":dict(sorted(Counter(r["gold"]+" -> "+r["actual"] for r in group).items()))}
            for family in sorted({r["family"] for r in group}):
                members = [r for r in group if r["family"] == family]
                stats.setdefault("families", {})[family] = {"n":len(members),"correct":sum(r["joint"] for r in members)}
            summary[suite][arm] = stats
        paired[suite] = {}
        by = {(r["id"],r["arm"]):r for r in annotated if r["suite"] == suite}
        for comparator in ("v2","broad"):
            gains, losses = [], []
            for g in gold_rows:
                key = g["id"]
                a,b = by[key,comparator]["joint"], by[key,"parameter"]["joint"]
                if a != b:
                    (gains if b else losses).append(key)
            paired[suite][comparator] = {"gained":gains,"lost":losses}
    return annotated, summary, paired


def run(data, out, workers, known):
    inputs = load_inputs(data, known=known)
    jobs = [(suite, i, c) for suite,(cases, _) in inputs.items() for i,c in enumerate(cases)]
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rumbo-parameter-") as temp:
        root = Path(temp)
        programs, pkg = build(root)
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(case_trial, *j, root, programs) for j in jobs]
            receipts = [f.result() for f in futures]
    packets = [r for batch, _, _ in receipts for r in batch]
    annotated, summary, paired = score(inputs, packets)
    prior.write(out/"packets.json", packets)
    (out/"events.jsonl").write_text("".join(events for _, events, _ in receipts))
    prior.write(out/"setup.json", [s for _,_,s in receipts])
    prior.write(out/"judgments.json", annotated)
    prior.write(out/"summary.json", {"pin":prior.PIN,"packages":pkg,"source_packaged_parity":True,
                                   "input_files_unchanged":True,"suites":summary,"pairs":paired})
    for suite in inputs:
        print(suite, {a: summary[suite][a]["joint"] for a in ARM_NAMES})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=HERE/"holdout")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--skip-known", action="store_true")
    p.add_argument("--verify-receipts", type=Path, help="rescore previously captured packets and check both surfaces")
    args = p.parse_args()
    if (HERE/"FREEZE.sha256").exists():
        verify_manifest(HERE/"FREEZE.sha256")
    if (args.data/"SHA256SUMS").exists():
        verify_manifest(args.data/"SHA256SUMS")
    if args.verify_receipts:
        inputs = load_inputs(args.data, known=not args.skip_known)
        grades, summary, pairs = score(inputs, read(args.verify_receipts/"packets.json"))
        assert grades == read(args.verify_receipts/"judgments.json")
        original = read(args.verify_receipts/"summary.json")
        assert summary == original["suites"] and pairs == original["pairs"]
        print("All stored decision, evidence, lineage and quotation scores reproduced.")
    else:
        run(args.data, args.out, args.workers, not args.skip_known)
