"""Validate the batch sequence and write the four-hour evidence report."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import gzip
import json
from pathlib import Path

from experiment import RECORD_ARMS, SOURCE_ARMS
from soak import PAIR_TYPES, START_SEED, code_digest


def summarize(path, dest, minimum_hours):
    digest=code_digest()
    sums=defaultdict(Counter)
    expected_first=START_SEED
    first_time=last_time=None
    credited=wall=cpu=0.
    batches=0
    failures=[]
    with path.open("rb") as raw:
        body=gzip.GzipFile(fileobj=raw) if path.suffix==".gz" else raw
        for line in body:
            record=json.loads(line)
            if record["digest"]!=digest or record["first"]!=expected_first or record["count"]<=0:
                raise ValueError("invalid hash or seed interval")
            end=expected_first+record["count"]
            modes=Counter(PAIR_TYPES[(n-START_SEED)%len(PAIR_TYPES)] for n in range(expected_first,end))
            expected_keys={mode+"/"+arm:count for mode,count in modes.items()
                           for arm in (SOURCE_ARMS if mode=="source_only" else RECORD_ARMS)}
            if set(expected_keys)!=set(record["metrics"]):
                raise ValueError("missing arm or scenario")
            for key,metrics in record["metrics"].items():
                if metrics["pairs"]!=expected_keys[key] or metrics["pairs"]!=metrics.get("passed",0)+metrics.get("errors",0):
                    raise ValueError("unaccounted pair count")
                if not 0<=metrics.get("distinguished_with_values",0)<=metrics.get("passed",0):
                    raise ValueError("invalid pair measurement")
                sums[key].update(metrics)
            if len(record["errors"])!=sum(m.get("errors",0) for m in record["metrics"].values()):
                raise ValueError("unaccounted errors")
            if abs(record["credited_seconds"]-min(record["seconds"],2*record["cpu_seconds"]))>1e-6:
                raise ValueError("invalid duration")
            begin,finish=map(datetime.fromisoformat,(record["start"],record["end"]))
            if finish < begin or (last_time and last_time>begin):
                raise ValueError("overlapping batch timestamps")
            first_time=first_time or begin;last_time=finish
            expected_first=end;credited+=record["credited_seconds"];wall+=record["seconds"];cpu+=record["cpu_seconds"]
            batches+=1;failures.extend(record["errors"])
    if not batches or credited<minimum_hours*3600:raise ValueError("requested duration is incomplete")
    text=["# Sustained paired-input results","",
          f"Tested **{expected_first-START_SEED:,} distinct seeds** in {batches:,} serial batches. "
          f"Credited time was {credited/3600:.5f} hours. Observed batch time was {wall/3600:.5f} hours and process CPU time was {cpu/3600:.5f} hours. "
          f"The first batch began at {first_time.isoformat()}; the last finished at {last_time.isoformat()}.",
          "",f"Seeds ran contiguously from {START_SEED} through {expected_first-1}. "
          f"There were {len(failures):,} structural errors. Each seed builds a pair of alternatives and runs every eligible method on both. "
          "One structural pass means the two render calls returned text inside the cap, preserved their inputs, and, for source-only reversals, applicable record-only controls returned identical outputs.",
          "", "A pair earns evidence credit when the two views differ and each contains its own correct reference value. "
          "The references are generated identifiers. This score cannot show that a renderer assigned the correct speaker, preserved every condition, or led a model to the right action. "
          "Target identifiers start with V, distractors start with D, and the retired-alias prompts and targets share the words current reference. A successful match need not involve following a replacement link. "
          "The human-language reader experiments directly assess recovery of the decision.",
          "", "| Pair type | Method | Pairs | Passed structural checks | Distinguished with both values | Identical views | Mean ms per two renders¹ |",
          "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for key,m in sorted(sums.items()):
        mode,arm=key.split("/")
        timing=m["pair_time_ns"]/1e6/m["passed"] if m["passed"] else 0
        text.append(f"| {mode} | {arm} | {m['pairs']:,} | {m['passed']:,} | {m['distinguished_with_values']:,} ({m['distinguished_with_values']/m['pairs']:.1%}) | {m['identical']:,} | {timing:.2f} |")
    text+=["","¹ Timings include making isolated input copies and checking for mutation. The canonical CLI handler also performs temporary file I/O and validation. Values are local harness measurements.",
           "", "The source-only pairs deliberately carry identical saved records and different user turns. A record-only method cannot distinguish those pairs. In the other scenarios the change is in the record itself. "
           "Caps vary among 350, 800 and 1,500 characters, with 9, 29, 52 or 81 items per record. Each batch earns the smaller of monotonic elapsed time and twice its process CPU time to limit credit for idle periods.",
           "","[Raw gzipped JSONL checkpoints](batches.jsonl.gz) · [Generator](../soak.py)",""]
    if failures:
        text+=["## Structural failures","",f"First replayable failures: {json.dumps(failures[:5])}",""]
    dest.write_text("\n".join(text))
    return dict(seeds=expected_first-START_SEED, batches=batches,credited_seconds=credited,cpu_seconds=cpu,wall_seconds=wall,errors=len(failures),
                renders_attempted=2*sum(m['pairs'] for m in sums.values()))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("log",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--minimum-hours",type=float,default=4)
    a=p.parse_args()
    print(json.dumps(summarize(a.log,a.output,a.minimum_hours)))
