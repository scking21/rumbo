"""Archive and independently verify the December 1 twenty-worker extension."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
OPEN = datetime.fromisoformat("2026-12-01T22:00:00+00:00")
CLOSE = datetime.fromisoformat("2026-12-01T23:00:00+00:00")
SOURCE = "da0c66b88f6f742168fcf6a9705ef65639dd273d"
PRIOR_COMMIT = "55091d637c35af8e51b4e34d698e85014c8625bb"
PRIOR_SUMMARY = "1fe9caca7d49ae9523e296f9be0ecf1d3749c095326ba2f61bdb2d8fd221c11e"
PINNED = {
    "SOURCE_SHA256SUMS": "f1e3d48d69825c552dfab89df56e06f2ec1a13839bbc6af61eea6eeba7872930",
    "cutoff_timing.py": "cafb4eb7e08ab26b0076c0cb8ef1d431058b7efdee4524a48c7233dc263dcecb",
    "cutoff_package.py": "8d3b0d0aad1adea28752fae4f87c3ed71cac44e60367e168d7f53df6284decbe",
    "summary.json": PRIOR_SUMMARY,
}
TARGET = 3325
NAMESPACE = 2
LANE_STRIDE = 10**11
ATTEMPT_STRIDE = 10**14
OUTCOMES = ("both_correct", "baseline_only", "candidate_only", "both_wrong")


def require(condition, error):
    if not condition:
        raise ValueError(error)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def utc(value):
    instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(instant.utcoffset() == timezone.utc.utcoffset(None), f"Expected UTC: {value}")
    return instant


def load_reference(lab, prior):
    for name, digest in PINNED.items():
        require(sha(prior / name) == digest, f"Pinned prior artifact differs: {name}")
    # Check executable source before importing it, including the complete lane roster.
    for line in (prior / "SOURCE_SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(sha(lab / name) == digest, f"Frozen source differs: {name}")
    sys.path[:0] = [str(lab), str(prior)]
    import audit
    import cutoff_package as old
    import cutoff_timing as timing
    require(old.source_manifest(lab) == (prior / "SOURCE_SHA256SUMS").read_text(), "Frozen source inventory differs")
    return audit, old, timing


def config(ledger, lab):
    cfg = read(ledger / "config.json")
    names = sorted(p.parent.name for p in (lab / "lanes").glob("*/experiment.py"))
    require(len(names) == 20 and names == cfg["lanes"], "Wrong lane roster")
    require(cfg["attempt"] == NAMESPACE and cfg["commit"] == SOURCE, "Wrong attempt or source commit")
    require((cfg["seconds"], cfg["batch_seconds"], cfg["max_gap"]) == (TARGET, 8, 12), "Wrong registered timings")
    require(OPEN <= utc(cfg["registered_utc"]) <= utc(read(ledger / "start.json")["utc"]) < CLOSE, "Gate outside registration window")
    return cfg


def disjoint(reference, report):
    previous = read(reference / "summary.json")
    require(previous["attempt"] == 1 and previous["source_commit"] == SOURCE, "Wrong prior result identity")
    require(previous["lanes"].keys() == report["lanes"].keys(), "Prior lane names differ")
    intervals = []
    for current in (previous, report):
        for name, lane in current["lanes"].items():
            first, end = lane["first_seed"], lane["next_seed"]
            start = current["attempt"] * ATTEMPT_STRIDE + int(name.split("_")[0]) * LANE_STRIDE
            require(first == start and first < end <= start + LANE_STRIDE and end - first == lane["trials"],
                    f"{name}: namespace, extent or trial count differs")
            intervals.append((first, end, name, current["attempt"]))
    intervals.sort()
    require(all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:])), "Overlapping committed seed ranges")
    return {"previous_commit": PRIOR_COMMIT, "previous_summary_sha256": PRIOR_SUMMARY, "checked_ranges": len(intervals),
            "prior_last_seed_inclusive": max(lane["next_seed"] for lane in previous["lanes"].values()) - 1,
            "extension_first_seed_inclusive": min(lane["first_seed"] for lane in report["lanes"].values())}


def pin(attempt, names):
    marks, beats = {}, {}
    for name in names:
        slot = attempt / name
        beat = read(slot / "heartbeat.json")
        number = beat["batch"]
        with (slot / "batches.jsonl").open("rb") as stream:
            line = next(itertools.islice(stream, number, number + 1))
        tip = json.loads(line)
        require(line.endswith(b"\n") and tip["batch"] == number and tip["chain"] == beat["chain"], f"{name}: unstable prefix")
        marks[name] = {"batches": number + 1, "next_seed": tip["first_seed"] + tip["trials"]}
        beats[name] = beat
    return {"lanes": marks}, beats


def snapshot(attempt, ledger, scope, names, old):
    if scope == "complete":
        require(read(attempt / "finished.json")["status"] == "complete", "Supervisor did not finish normally")
        old.snapshot(attempt, ledger)
        shutil.copyfile(attempt.parent / "complete.json", ledger / "complete.json")
    else:
        marks, beats = pin(attempt, names)
        old.snapshot(attempt, ledger, marks)
        for name in names:
            shutil.copyfile(attempt / name / "ready.json", ledger / name / "ready.json")
            save(ledger / name / "heartbeat.json", beats[name])


def observe():
    return {"utc": datetime.now(timezone.utc).isoformat(), "monotonic_ns": time.monotonic_ns(),
            "linux_boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip()}


def audit_anchors(folder, ledger, report, audit):
    records = []
    for path in sorted((folder / "anchors").glob("*.json")):
        anchor = read(path)
        require(set(anchor["tips"]) == set(report["lanes"]), "Anchor roster differs")
        require(anchor["scope"] == "prefix" and anchor["attempt"] == NAMESPACE and anchor["source_commit"] == SOURCE,
                "Anchor has a different source or attempt")
        bound = utc(anchor["observed_utc"])
        require(OPEN < bound <= utc(read(folder / "observation.json")["utc"]), "Anchor capture outside its window")
        end_times, credits = [], []
        for name, item in anchor["tips"].items():
            rows = audit.ledger(ledger / name, "batches.jsonl")
            count = item["batches"]
            require(0 < count <= len(rows), f"{name}: anchored prefix exceeds final ledger")
            row = rows[count - 1]
            require(item == {"batches": count, "next_seed": row["first_seed"] + row["trials"], "chain": row["chain"]},
                    f"{name}: prefix has changed")
            require(utc(row["end_utc"]) <= bound, f"{name}: checkpoint tip after capture")
            end_times.append(row["end_ns"])
            credits.append(row["total_credited_ns"])
        require(sum(x["batches"] for x in anchor["tips"].values()) == anchor["batches"] and
                sum(x["next_seed"] - report["lanes"][n]["first_seed"] for n, x in anchor["tips"].items()) == anchor["trials"],
                "Anchor totals differ")
        require(anchor["min_credited_ns"] == min(credits) and
                anchor["shared_ns"] == min(end_times) - max(r["first_begin_ns"] for r in report["lanes"].values()),
                "Checkpoint time metrics differ")
        records.append({"file": path.name, "sha256": sha(path)})
    return records


def check(folder, lab, prior, audit, old, timing):
    ledger = folder / "ledger"
    cfg = config(ledger, lab)
    receipt = read(folder / "observation.json")
    full = receipt["scope"] == "complete"
    require(receipt["scope"] in ("complete", "prefix"), "Unknown evidence scope")
    cut = utc(receipt["utc"])
    require(OPEN < cut < CLOSE and cfg["boot_id"] == receipt["linux_boot_id"], "Out-of-window observation or different boot")
    report = audit.collect(ledger, complete=full)
    stamps = timing.validate(ledger, report, cut, stopped_monotonic_ns=receipt["monotonic_ns"])
    require(all(row["heartbeat"] == "matches_tail" and row["done_receipt"] == full for row in stamps["lanes"].values()),
            "Heartbeat or closing-receipt state differs")
    require(not list(ledger.glob("*/failure.json")), "Worker wrote a failure receipt")
    if full:
        final = read(ledger / "finished.json")
        stop = read(ledger / "stop.json")
        require(final == read(ledger / "complete.json") and final == {"status": "complete", "attempt": NAMESPACE,
                "utc": final["utc"], "gate": read(ledger / "start.json")}, "Controller and supervisor finish receipts differ")
        require(stop["reason"] == "threshold measured for every lane" and
                utc(stamps["gate"]["utc"]) < utc(stop["utc"]) <= utc(final["utc"]) <= cut, "Unexpected stopping timeline")
        require(all(utc(row["last_utc"]) <= utc(final["utc"]) for row in report["lanes"].values()),
                "Last batch after supervisor finish")
    else:
        require(all(not (ledger / name).exists() for name in ("stop.json", "finished.json", "complete.json")), "Unexpected prefix closure")
    ranges = disjoint(prior, report)
    examples = old.example_coverage(ledger, report, audit)
    require(all(not r["uncommitted_tail_seeds"] for r in examples.values()), "Uncommitted example in published result")
    sums = {key: sum(row[key] for row in report["lanes"].values()) for key in OUTCOMES}
    require(sum(sums.values()) == report["trials"], "Global paired outcomes differ from trials")
    anchors = audit_anchors(folder, ledger, report, audit)
    return report, {"scope": receipt["scope"], "registered_target_seconds": TARGET,
                    "duration_requirement_met": min(report["shared_ns"], report["minimum_credited_ns"]) >= TARGET * 10**9,
                    "completed_workers": sum(r["done_receipt"] for r in stamps["lanes"].values()),
                    "seeds": ranges, "examples": examples, "timing": stamps, "outcomes": sums, "anchors": anchors}


def replay(ledger, names, lab):
    def one(name):
        cmd = [sys.executable, "-B", str(lab / "audit.py"), str(ledger), "--one-lane", name]
        output = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, text=True,
                                env={**os.environ, "PYTHONHASHSEED": "0"}, timeout=60)
        return json.loads(output.stdout)
    # The frozen replay loads lane-local modules, some of which share names. Each lane gets its own interpreter.
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one, names))


def make_anchor(report, observation):
    return {"attempt": report["attempt"], "source_commit": report["source_commit"], "scope": observation["scope"],
            "observed_utc": observation["utc"], "trials": report["trials"], "batches": report["batches"],
            "min_credited_ns": report["minimum_credited_ns"], "shared_ns": report["shared_ns"],
            "tips": {name: {key: lane[key] for key in ("batches", "next_seed", "chain")} for name, lane in report["lanes"].items()}}


def render(report, evidence, observation):
    full = evidence["scope"] == "complete"
    total = report["trials"]
    lanes = report["lanes"]
    sample = report["replays"]
    status = "completed run" if full else "verified checkpoint"
    explanation = (f"The controller recorded normal completion and all {evidence['completed_workers']} workers supplied matching closing receipts."
                   if full else "This checkpoint captures one committed heartbeat per worker. The workers were still running at capture.")
    counts = evidence["outcomes"]
    lines = [
        f"# Twenty-worker extension, {status}", "",
        f"The extension produced **{total:,} paired trials in {report['batches']:,} batches** through the capture at {observation['utc']}. "
        f"The workers overlapped for **{report['shared_ns']/1e9:,.3f} seconds**. The shortest credited time on a lane was "
        f"**{report['minimum_credited_ns']/1e9:,.3f} seconds**. {explanation}", "",
        f"The common gate opened at {evidence['timing']['gate']['utc']}. Both duration targets were {TARGET:,} seconds within the "
        "authorized December 1 window of 22:00–23:00 UTC (4–5 p.m. Central). Each lane generated seeded requests and evaluated "
        "two local policies against its fixed reference answer. The workers shared a host and used "
        f"{report['total_cpu_ns']/3.6e12:.3f} process CPU-hours in total. Credited seconds exclude checkpoint writes.", "",
        f"This is attempt 2 at source revision `{SOURCE}`. All 20 current seed ranges are disjoint from each other and the 20 ranges "
        "in the earlier run. Counts and duration on this page cover only the extension. Repeated public inputs are possible across "
        "different seeds. These measurements describe generator behavior and local CPU work. "
        f"[Earlier run at its cutoff](https://github.com/scking21/rumbo/tree/{PRIOR_COMMIT}/experiments/intent-twenty/results)", "",
        "## Paired outcomes", "",
        f"Both policies matched the reference on {counts['both_correct']:,} trials. Only the candidate matched on "
        f"{counts['candidate_only']:,}, only the baseline matched on {counts['baseline_only']:,}, and both missed on "
        f"{counts['both_wrong']:,}. Lanes have different throughputs, so the table retains each comparison's own denominator.", "",
        "| Lane | Paired trials | Baseline exact | Candidate exact | Baseline only | Candidate only | Credited seconds |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, lane in lanes.items():
        n = lane["trials"]
        lines.append(f"| {name} | {n:,} | {lane['baseline_correct']/n:.2%} | {lane['candidate_correct']/n:.2%} | "
                     f"{lane['baseline_only']:,} | {lane['candidate_only']:,} | {lane['credited_ns']/1e9:,.3f} |")
    lines.extend(["", "## Verification", "",
                  f"The audit verified all {report['batches']:,} linked batch records and their UTC and monotonic bounds. Its largest "
                  f"observed worker or checkpoint gap was {max(x['max_observed_gap_ns'] for x in lanes.values())/1e9:.3f} seconds, "
                  "below the 12-second limit. Each worker committed an eight-second batch at a time. The frozen audit regenerated "
                  f"one predetermined full batch for each of the {len(sample)} lanes, covering {sum(s['trials'] for s in sample):,} trials. "
                  f"All {sum(s['examples'] for s in sample):,} archived examples were regenerated. The sampled canonical output digests "
                  "and paired outcome counts matched. [Summary and replay selections](summary.json) · [Timing, counts and seed checks](verification.json) "
                  "· [Raw compressed ledgers and receipts](ledger/) · [Checkpoint chain tips](anchor.json)", "",
                  "From this archive directory inside the repository checkout, run the following commands. The verifier uses the source and "
                  "earlier summary pinned by SHA-256 in the extension packager.", "", "```sh", "sha256sum -c SHA256SUMS",
                  "python3 -B extension_archive.py verify . --replay", "```", ""])
    return "\n".join(lines)


def build(args, lab, prior, audit, old, timing):
    output = args.output.resolve()
    require(not output.exists(), f"Output already exists: {output}")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".extension-build-") as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir()
        names = config(args.attempt, lab)["lanes"]
        ledger = stage / "ledger"
        snapshot(args.attempt, ledger, args.scope, names, old)
        observed = {**observe(), "scope": args.scope}
        save(stage / "observation.json", observed)
        if args.anchors:
            (stage / "anchors").mkdir()
            for path in args.anchors:
                shutil.copyfile(path / "anchor.json", stage / "anchors" / (path.name + ".json"))
        report, checks = check(stage, lab, prior, audit, old, timing)
        samples = replay(ledger, names, lab)
        old.check_replays({**report, "replays": samples}, report, audit, ledger)
        summary = {**report, "replays": samples}
        save(stage / "summary.json", summary)
        save(stage / "verification.json", checks)
        save(stage / "anchor.json", make_anchor(report, observed))
        shutil.copyfile(Path(__file__), stage / "extension_archive.py")
        (stage / "README.md").write_text(render(summary, checks, observed), encoding="utf-8")
        (stage / "SHA256SUMS").write_text(old.manifest(stage))
        old.verify_manifest(stage)
        stage.rename(output)
    print(f"{args.scope}: {report['batches']:,} batches, {report['trials']:,} trials, {len(samples)} replays at {output}", flush=True)


def verify(args, lab, prior, audit, old, timing):
    folder = args.folder.resolve()
    old.verify_manifest(folder)
    report, checked = check(folder, lab, prior, audit, old, timing)
    summary = read(folder / "summary.json")
    observed = read(folder / "observation.json")
    old.check_replays(summary, report, audit, folder / "ledger")
    require(checked == read(folder / "verification.json"), "Verification receipt differs")
    require(make_anchor(report, observed) == read(folder / "anchor.json"), "Anchor differs")
    require(render(summary, checked, observed) == (folder / "README.md").read_text(encoding="utf-8"), "Human-readable report differs")
    if args.replay:
        require(replay(folder / "ledger", report["lanes"], lab) == summary["replays"], "Independent sample regeneration differs")
    print(f"Verified {checked['scope']} with {len(report['lanes'])} lanes, {report['batches']:,} batches and {report['trials']:,} paired trials.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    pack = sub.add_parser("build")
    pack.add_argument("attempt", type=Path)
    pack.add_argument("output", type=Path)
    pack.add_argument("--scope", choices=("prefix", "complete"), required=True)
    pack.add_argument("--anchors", nargs="+", type=Path)
    check_parser = sub.add_parser("verify")
    check_parser.add_argument("folder", type=Path)
    check_parser.add_argument("--replay", action="store_true")
    for p in (pack, check_parser):
        p.add_argument("--lab", type=Path, help="Frozen intent-twenty source directory")
        p.add_argument("--prior", type=Path, help="Published prior attempt's results directory")
    args = parser.parse_args()
    lab = args.lab or next((p for p in (HERE, *HERE.parents) if (p / "audit.py").is_file()), None)
    require(lab is not None, "Supply --lab or put the archive under experiments/intent-twenty")
    lab = lab.resolve()
    prior = (args.prior or lab / "results").resolve()
    audit, old, timing = load_reference(lab, prior)
    if args.command == "build":
        build(args, lab, prior, audit, old, timing)
    else:
        verify(args, lab, prior, audit, old, timing)


if __name__ == "__main__":
    main()
