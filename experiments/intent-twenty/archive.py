"""Package a finished continuous attempt with independently auditable results."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from audit import collect, ledger
from campaign import BASE, read


def copy_compressed(src, dst):
    with src.open("rb") as source, dst.open("wb") as output:
        with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0, compresslevel=6) as gz:
            shutil.copyfileobj(source, gz)


def elapsed(ns):
    return f"{ns / 1e9:,.3f}"


def render(report, cfg):
    lanes = report["lanes"]
    lines = ["# Three-hour continuous results", "",
             f'All {len(lanes)} lane processes overlapped for **{elapsed(report["shared_ns"])} seconds**. '
             f'The least active-time credit for an individual lane was **{elapsed(report["minimum_credited_ns"])} seconds**. '
             f'Together they executed **{report["trials"]:,} paired trials** in {report["batches"]:,} committed batches. '
             f'The processes consumed {report["total_cpu_ns"]/3.6e12:.3f} CPU-hours in total on a shared host.',
             "",f'The source commit was `{report["source_commit"]}`. Each trial evaluates the baseline and candidate on the same input. '
             'Repeated strings and related cases are possible even when the seeds differ. Rates below are descriptive properties of each generator. '
             'The study does not estimate an overall gain in production or hours of model inference.',"",
             "| Experiment | Paired trials | Baseline exact | Candidate exact | Candidate-only wins | Baseline-only wins | Credited seconds | CPU seconds |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, row in lanes.items():
        n=row["trials"]
        lines.append(f'| [{name}](../lanes/{name}/README.md) | {n:,} | {row["baseline_correct"]/n:.2%} | '
                     f'{row["candidate_correct"]/n:.2%} | {row["candidate_only"]:,} | {row["baseline_only"]:,} | '
                     f'{elapsed(row["credited_ns"])} | {elapsed(row["cpu_ns"])} |')
    checked=sum(r["trials"] for r in report["replays"])
    lines += ["","## Evidence and replay","",
              f'All {len(lanes)} batch chains and contiguous seed ranges verified. A predetermined complete batch in every lane was regenerated from source, '
              f'rerunning {checked:,} cases, and every archived first example was regenerated. The nominal checkpoint interval was {cfg["batch_seconds"]} seconds. '
              f'The largest observed gap within a step or between batches was {max(r["max_observed_gap_ns"] for r in lanes.values())/1e9:.3f} seconds. '
              f'A clock jump or gap over {cfg["max_gap"]} seconds invalidates the entire attempt. Checkpoint writes are excluded from credited time.',
              "", "The JSON report includes paired outcomes by case family, process CPU time, monotonic bounds, final chain digests and approximate distinct public inputs. "
              "The cardinality sketches use 256 registers, with an approximate 6.5% relative standard error outside the small-cardinality range. "
              "A distinct public input can share a decision structure with another input. Machine resources and the source revision are in the configuration.",
              "", "[Machine-readable report](summary.json) · [Per-lane timestamped checkpoints and examples](ledger/) · [Evidence manifest](SHA256SUMS)",
              "", "From the repository root, run:", "", "```sh",
              "python3 -B experiments/intent-twenty/audit.py experiments/intent-twenty/results/ledger --replay",
              "```", ""]
    return "\n".join(lines)


def build(folder,out):
    if out.exists():
        raise FileExistsError(out)
    # The standalone audit re-executes each lane in its own import namespace.
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        tmp=Path(scratch)/"results"
        artifact=tmp/"ledger"
        artifact.mkdir(parents=True)
        for name in ("config.json","start.json","stop.json","finished.json"):
            shutil.copyfile(folder/name, artifact/name)
        cfg=read(artifact/"config.json")
        for lane in cfg["lanes"]:
            source=folder/lane
            dest=artifact/lane
            dest.mkdir()
            for name in ("batches.jsonl","examples.jsonl"):
                copy_compressed(source/name,dest/(name+".gz"))
            shutil.copyfile(source/"done.json",dest/"done.json")
        subprocess.run([sys.executable,"-B",str(BASE/"audit.py"),str(artifact),"--replay","--out",str(tmp/"summary.json")],check=True)
        report=read(tmp/"summary.json")
        (tmp/"README.md").write_text(render(report,cfg))
        files=sorted(p for p in tmp.rglob("*") if p.is_file())
        (tmp/"SHA256SUMS").write_text("".join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(tmp)}\n' for p in files))
        tmp.rename(out)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("attempt",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    build(a.attempt.resolve(),a.output.resolve())
