#!/usr/bin/env python3
"""Plot a packaged twenty-lane archive and write a same-stem .metrics.json sidecar.

Usage: python3 -B plot.py ARCHIVE OUTPUT.png
Dependencies: Python standard library and Matplotlib. Reads only packaged files.
"""
import argparse
from collections import Counter
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MaxNLocator


NS = 1_000_000_000
MINUTE = 60 * NS
OUTCOMES = ("both_correct", "baseline_only", "candidate_only", "both_wrong")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def intersection(a, b, left, right):
    return max(0, min(b, right) - max(a, left))


def load_lanes(folder):
    manifest = {n: h for h, n in (line.split("  ", 1) for line in (folder / "SHA256SUMS").read_text().splitlines())}
    def checked(path):
        require(manifest.get(path.relative_to(folder).as_posix()) == digest(path), f"Archive checksum mismatch: {path}")
        return path
    summary = read(checked(folder / "summary.json"))
    audit = read(checked(folder / "verification.json"))
    gate = audit["timing"]["gate"]
    paths = sorted(folder.glob("ledger/*/batches.jsonl.gz"))
    require(len(paths) == 20 and {p.parent.name for p in paths} == set(summary["lanes"]), "Expected twenty archived lanes")
    lanes = {}
    for path in paths:
        name = path.parent.name
        with gzip.open(checked(path), "rt", encoding="utf-8") as fp:
            rows = [json.loads(line) for line in fp]
        reference = summary["lanes"][name]
        previous_end = gate["monotonic_ns"]
        previous_chain = "0" * 64
        totals = Counter()
        for i, r in enumerate(rows):
            begin, end, credit = r["begin_ns"], r["end_ns"], r["credited_ns"]
            require(r["batch"] == i and r["lane"] == name and r["previous"] == previous_chain, f"{name}: batch linkage")
            require(previous_end <= begin < end and 0 <= credit <= end - begin + 1_000, f"{name}: invalid duration")
            require(r["cpu_ns"] >= 0 and r["trials"] > 0, f"{name}: work counts")
            counts = [sum(values[j] for values in r["slices"].values()) for j in range(4)]
            require(sum(counts) == r["trials"], f"{name}: paired outcomes")
            totals.update(dict(zip(OUTCOMES, counts)))
            for key in ("credited_ns", "cpu_ns", "trials"):
                totals[key] += r[key]
            require(totals["credited_ns"] == r["total_credited_ns"], f"{name}: running credit")
            previous_end, previous_chain = end, r["chain"]
        require(rows and all(reference[key] == value for key, value in totals.items()), f"{name}: totals differ")
        require(len(rows) == reference["batches"] and previous_chain == reference["chain"], f"{name}: archive tip")
        require(rows[0]["begin_ns"] == reference["first_begin_ns"] and rows[-1]["end_ns"] == reference["last_end_ns"],
                f"{name}: first/last bounds")
        lanes[name] = rows
    checkpoints = []
    for path in [*sorted(folder.glob("anchors/*.json")), folder / "anchor.json"]:
        anchor = read(checked(path))
        latest = 0
        count = 0
        trials = 0
        require(set(anchor["tips"]) == set(lanes), f"{path.name}: anchor roster")
        for name, tip in anchor["tips"].items():
            n = tip["batches"]
            require(0 < n <= len(lanes[name]), f"{name}: anchor batch index")
            r = lanes[name][n - 1]
            require(r["chain"] == tip["chain"] and r["first_seed"] + r["trials"] == tip["next_seed"], f"{name}: archive prefix link")
            count += n
            trials += sum(b["trials"] for b in lanes[name][:n])
            latest = max(latest, r["end_ns"])
        require((count, trials) == (anchor["batches"], anchor["trials"]), f"{path.name}: anchor counts")
        checkpoints.append({"file": path.relative_to(folder).as_posix(), "last_anchored_end_ns": latest,
                            "batches": count, "paired_trials": trials, "observed_utc": anchor["observed_utc"]})
    return summary, audit, lanes, checkpoints


def measure(summary, audit, lanes, checkpoints):
    gate = audit["timing"]["gate"]["monotonic_ns"]
    left = max(rows[0]["begin_ns"] for rows in lanes.values())
    right = min(rows[-1]["end_ns"] for rows in lanes.values())
    last = max(rows[-1]["end_ns"] for rows in lanes.values())
    common = right - left
    require(common > 0, "No common span")
    edges = list(range(gate, last, MINUTE)) + [last]
    cells, details, changes, work = [], {}, Counter(), Counter()
    for name, rows in lanes.items():
        covered = [0] * (len(edges) - 1)
        covered_inside = credit_inside_lb = total_credit = cpu = excess_count = max_excess = 0
        for r in rows:
            a, b, credit = r["begin_ns"], r["end_ns"], r["credited_ns"]
            span = b - a
            inside = intersection(a, b, left, right)
            if inside:
                changes[max(a, left)] += 1
                changes[min(b, right)] -= 1
            covered_inside += inside
            total_credit += credit
            cpu += r["cpu_ns"]
            excess = max(0, credit - span)
            excess_count += bool(excess)
            max_excess = max(max_excess, excess)
            # No credit from an overclaiming batch enters the conservative bound.
            if not excess:
                credit_inside_lb += max(0, credit - (span - inside))
            work[b] += r["trials"]
            for j in range((a-gate)//MINUTE, (b-1-gate)//MINUTE + 1):
                covered[j] += intersection(a, b, edges[j], edges[j+1])
        require(sum(covered) == sum(r["end_ns"] - r["begin_ns"] for r in rows), f"{name}: binned time mismatch")
        require(0 <= credit_inside_lb <= covered_inside <= common, f"{name}: invalid inside coverage")
        cells.append([100 * t / (b - a) for t, a, b in zip(covered, edges, edges[1:])])
        details[name] = {"credited_ns": total_credit, "cpu_ns": cpu, "batch_span_ns_in_common": covered_inside,
                         "credit_ns_in_common_lower_bound": credit_inside_lb, "missing_ns_in_common_upper_bound": common-credit_inside_lb,
                         "uncovered_ns_gate_to_last": last-gate-sum(covered), "batch_coverage_ns_by_bin": covered,
                         "excess_batches_excluded_from_bound": excess_count, "maximum_excess_ns": max_excess}
    active = all_batch_spans = 0
    previous = left
    for mark, delta in sorted(changes.items()):
        if active == len(lanes):
            all_batch_spans += mark - previous
        active += delta
        previous = mark
    simple_lower = max(0, common - sum(d["missing_ns_in_common_upper_bound"] for d in details.values()))
    # Known checkpoint gaps can overlap. Count their union only once, then use
    # a union bound for uncertain within-batch gaps on the all-lane intersection.
    internal_missing_upper = sum(d["batch_span_ns_in_common"] - d["credit_ns_in_common_lower_bound"]
                                 for d in details.values())
    lower = max(0, all_batch_spans - internal_missing_upper)
    minimum = min(d["credited_ns"] for d in details.values())
    cpu = sum(d["cpu_ns"] for d in details.values())
    batches = sum(map(len, lanes.values()))
    trials = sum(work.values())
    require(0 <= simple_lower <= lower <= all_batch_spans <= common, "Simultaneous duration bounds inconsistent")
    require((common, minimum, cpu, batches, trials) ==
            (summary["shared_ns"], summary["minimum_credited_ns"], summary["total_cpu_ns"], summary["batches"], summary["trials"]),
            "Raw totals or durations differ from archive summary")
    outcome_counts = {k: sum(d[k] for d in summary["lanes"].values()) for k in OUTCOMES}
    require(outcome_counts == audit["outcomes"] and sum(outcome_counts.values()) == trials, "Archive outcome totals differ")
    metric = {"scope": audit["scope"], "gate": audit["timing"]["gate"], "clock": audit["timing"]["clock"],
              "source_commit": summary["source_commit"], "last_end_ns": last, "elapsed_ns": last-gate,
              "common_interval_begin_ns": left, "common_interval_end_ns": right, "common_first_to_last_span_ns": common,
              "shortest_lane_credited_ns": minimum, "sum_lane_credited_wall_ns": sum(d["credited_ns"] for d in details.values()),
              "sum_process_cpu_ns": cpu, "simultaneous_credited_wall_ns_lower_bound": lower,
              "whole_common_interval_union_lower_bound_ns": simple_lower,
              "simultaneous_batch_span_ns_upper_bound_for_credit": all_batch_spans,
              "internal_uncredited_ns_in_common_upper_bound_summed": internal_missing_upper,
              "excess_credit_batches": sum(d["excess_batches_excluded_from_bound"] for d in details.values()),
              "max_excess_credit_ns": max(d["maximum_excess_ns"] for d in details.values()),
              "union_bound_definition": "Within common interval I, inside credit per batch >= max(0, credit - batch wall time outside I). "
                  "Any batch overclaiming its elapsed time by <=1000 ns contributes zero to this bound; larger discrepancies fail. "
                  "Sum non-overlapping batches per lane. All-lane credited wall >= max(0, |I| - sum of lane missing-time upper bounds). "
                  "For the tighter reported lower bound, intersect all twenty sets of batch spans, then subtract the sum across lanes of "
                  "(per-lane batch span inside I minus its lower bound on credited wall inside I). This subtracts known checkpoint "
                  "gaps only once. Both bounds rely on within-batch credit representing elapsed time inside the batch. "
                  "The duration can comprise multiple intervals. Simultaneous CPU scheduling is unmeasured.",
              "batches": batches, "paired_trials": trials, "paired_outcomes": outcome_counts, "checkpoints": checkpoints,
              "elapsed_bin_edges_ns": [v-gate for v in edges], "lanes": details}
    return metric, cells, work


def render(metric, cells, work, output):
    ink, slate, teal = "#142b37", "#48626d", "#176b75"
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": ink, "axes.labelcolor": slate,
                         "xtick.color": slate, "ytick.color": slate, "font.size": 10, "axes.linewidth": .7})
    fig = plt.figure(figsize=(12.8, 11.1), facecolor="white")
    left, right = .163, .923
    upper = fig.add_axes([left, .693, right-left, .133])
    lower = fig.add_axes([left, .159, right-left, .438], sharex=upper)
    fig.text(.047, .967, "Twenty deterministic workers over elapsed time", fontsize=25, weight="bold")
    gate = metric["gate"]
    date = datetime.fromisoformat(gate["utc"]).strftime("%d %b %Y  ·  %H:%M:%S UTC")
    fig.text(.049, .939, f"Common gate  {date}     |     {metric['paired_trials']:,} paired trials in {metric['batches']:,} committed batches", color=slate, fontsize=12)
    cards = [("Common first-to-last span", "common_first_to_last_span_ns"), ("Shortest credited lane", "shortest_lane_credited_ns"),
             ("All-lane credited lower bound", "simultaneous_credited_wall_ns_lower_bound"), ("Process CPU, summed", "sum_process_cpu_ns")]
    for x, (label, key) in zip([.049,.285,.508,.77], cards):
        fig.text(x,.899,label,fontsize=10,color=slate)
        fig.text(x,.87,f"{metric[key]/NS:,.3f} s",fontsize=19,weight="bold",color=ink)
    gate_ns = gate["monotonic_ns"]
    x, y = [0], [0]
    for t, n in sorted(work.items()):
        x.append((t-gate_ns)/MINUTE)
        y.append(y[-1]+n)
    upper.step(x, y, where="post", color=teal, lw=2.1)
    upper.fill_between(x, y, step="post", color="#e0eeee")
    upper.plot(x[-1],y[-1],"o",color=teal,ms=4,clip_on=False)
    upper.set_title("Cumulative paired trials at batch completion", loc="left", fontsize=13, weight="bold", pad=8)
    upper.yaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
    upper.yaxis.set_major_formatter(FuncFormatter(lambda n,_: f"{n/1e6:g}M" if y[-1]>=1e6 else f"{n/1000:g}k"))
    upper.set_ylim(bottom=0,top=y[-1]*1.08)
    upper.tick_params(axis="x", bottom=False, labelbottom=False)
    upper.grid(axis="y", color="#dce4e5", lw=.7)
    upper.set_axisbelow(True)
    for s in ("left","right","top","bottom"):
        upper.spines[s].set_visible(False)
    # Previous archives can have uneven lane tips. Mark their latest batch ends on the x-axis only.
    anchors = sorted((a for a in metric["checkpoints"] if a["file"] != "anchor.json"), key=lambda a:a["last_anchored_end_ns"])
    last_labeled = -1.0
    for ordinal, a in enumerate(anchors, 1):
        minute = (a["last_anchored_end_ns"]-gate_ns)/MINUTE
        upper.axvline(minute,color=slate,lw=.7,ls=":",alpha=.7)
        upper.plot(minute,0,"v",color=slate,ms=5,clip_on=False)
        if minute-last_labeled >= .045*x[-1]:
            upper.annotate(f"P{ordinal}",(minute,0),xytext=(3,3),textcoords="offset points",fontsize=8,color=slate)
            last_labeled=minute
    upper.annotate("Archive tip",(x[-1],y[-1]),xytext=(-3,6),textcoords="offset points",ha="right",fontsize=8,color=slate)
    fig.text(left,.651, "Committed batch coverage by lane",fontsize=13,weight="bold")
    fig.text(left,.630, "Share of each time bin between logged batch start and end",fontsize=10,color=slate)
    palette = ["#f4e7da","#cddce0","#a1c6cd","#639ba5","#226375"]
    labels = ["<95%","95–98%","98–99%","99–99.5%","99.5–100%"]
    edges = [v/MINUTE for v in metric["elapsed_bin_edges_ns"]]
    lower.pcolormesh(edges,range(21),cells,cmap=ListedColormap(palette),norm=BoundaryNorm([0,95,98,99,99.5,100.001],5),
                     shading="flat",linewidth=0,antialiased=False)
    lower.set_ylim(20,0)
    lower.set_xlim(0,edges[-1])
    lower.set_yticks([i+.5 for i in range(20)],labels=[s.replace("_"," ",1).replace("_"," ").replace(" csv"," CSV") for s in metric["lanes"]])
    lower.tick_params(axis="y",length=0,labelsize=9,pad=6)
    lower.tick_params(axis="x",length=3,labelsize=10)
    lower.xaxis.set_major_locator(MaxNLocator(nbins=9,steps=[1,2,2.5,5,10],min_n_ticks=3))
    lower.set_xlabel("Minutes since the common gate",labelpad=7)
    for i in range(1,20):
        lower.axhline(i,color="white",lw=.5,alpha=.72)
    for t in edges[1:-1]:
        lower.axvline(t,color="white",lw=.38,alpha=.52)
    lower.text(1.01,1.014,"Gap (s)",transform=lower.transAxes,fontsize=9,color=slate,weight="bold")
    for i,d in enumerate(metric["lanes"].values()):
        lower.text(1.012,i+.5,f"{d['uncovered_ns_gate_to_last']/NS:,.2f}",transform=lower.get_yaxis_transform(),va="center",fontsize=9,color=slate)
    for spine in lower.spines.values():
        spine.set_visible(False)
    handles = [Patch(facecolor=c,label=l) for c,l in zip(palette,labels)]
    fig.legend(handles=handles,loc="center",bbox_to_anchor=(.49,.095),ncol=5,frameon=False,
               handlelength=1.5,handleheight=.9,columnspacing=2.0,fontsize=10)
    last_seconds = (metric["elapsed_bin_edges_ns"][-1]-metric["elapsed_bin_edges_ns"][-2])/NS
    fig.text(.049,.063,f"Bins are 60 s except the final {last_seconds:.2f} s. Gap sums uncovered time from the gate through the last lane finish.",fontsize=10,color=slate)
    fig.text(.049,.041,"The common span includes gaps. The bound counts cumulative wall time shared by every lane. CPU sums on-processor time.",fontsize=10,color=slate)
    anchor_note = " Triangles mark the latest batch end in earlier archived checkpoints." if anchors else ""
    fig.text(.049,.019,"Data from archived per-lane batches and clock receipts."+anchor_note,fontsize=9,color=slate)
    fig.savefig(output,dpi=160,facecolor="white",metadata={"Software":"Matplotlib"})
    plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    require(args.output.suffix.lower()==".png","Output must end in .png")
    summary,audit,lanes,checkpoints=load_lanes(args.archive)
    metric,cells,series=measure(summary,audit,lanes,checkpoints)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    render(metric,cells,series,args.output)
    sidecar=args.output.with_suffix(".metrics.json")
    sidecar.write_text(json.dumps(metric,indent=2,sort_keys=True)+"\n")
    print(json.dumps({k:metric[k] for k in ("paired_trials","batches","common_first_to_last_span_ns","shortest_lane_credited_ns",
                     "simultaneous_credited_wall_ns_lower_bound","whole_common_interval_union_lower_bound_ns","sum_process_cpu_ns")},sort_keys=True))
    print(sidecar)


if __name__=="__main__":
    main()
