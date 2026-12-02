# Independent lookup workload replication

This experiment uses the original lane 10 Scan and Index constructors, update methods and queries. Its data generator, timing driver and chronological-compaction oracle were written independently. The question is how lookup speed changes when callers also pay to build and maintain the index.

## Results

At 4,096 initial events, the index cut warm lookup CPU time by a median **678×** for the team workload and **2,144×** for dispatch. Those factors span different final history sizes and traffic mixes. The comparable team trace ends at 5,120 events, the same length as the original lane's roughly 989× wall-clock result. Including construction and updates brought the team advantage down to **7.35×** for 64 reads. For a single read, the team's scan used **0.17×** the CPU time of building, updating and querying the index.

| Profile | Initial + new events | Warm reads only | Entire session, 1 read | 4 reads | 8 reads | 16 reads | 64 reads |
|---|---|---:|---:|---:|---:|---:|---:|
| Team | 64 + 16 | 12.91× | 0.42× | 0.55× | 0.83× | 1.54× | 3.72× |
| Team | 512 + 128 | 100.37× | 0.16× | 0.59× | 1.02× | 1.90× | 5.59× |
| Team | 4,096 + 1,024 | 678.39× | 0.17× | 0.49× | 1.11× | 2.00× | 7.35× |
| Dispatch | 64 + 64 | 24.87× | 0.36× | 0.59× | 0.85× | 1.44× | 3.98× |
| Dispatch | 512 + 512 | 231.67× | 0.13× | 0.43× | 0.76× | 1.52× | 6.11× |
| Dispatch | 4,096 + 4,096 | 2,143.50× | 0.15× | 0.40× | 0.83× | 1.35× | 6.69× |

Values above 1 favor the index. For the largest team workload, the eight-read index won four of six timing pairs. At 16 reads it won six of six. The largest dispatch workload crossed from a median 0.83× at eight reads (one win in six) to 1.35× at 16 (five wins in six). All six configurations favored the scan at one and four reads on median and the index at 16 and 64. The grid locates an approximate crossover for each trace. The original seven-query estimate concerned reads in a burst after a single append batch. Different mixes of appends and reads shift that threshold.

Across 18 held-out histories, each implementation matched all **3,240** oracle checks. Among 2,304 warm request positions, the team workload returned an idle queue 450 times in 1,152 and dispatch returned an idle queue 906 times in 1,152. Team and dispatch differ together in owner skew, negatives, task pool size and update volume, so their difference cannot be attributed to any one variable.

The run completed 216 paired timings on CPython 3.12.14 at nice level 15. It used 7.34 CPU seconds over 342.02 elapsed seconds. The concurrent 20-lane campaign continued advancing across all 235 guard checks. Scheduling dominated wall-clock batches. For the largest team workload, median wall time for 128 warm lookups was 5.83 seconds for the scan and 184 µs for the index. This makes the wall ratio a poor estimate of a deployment's lookup latency. The table therefore uses process CPU time. The six within-pair CPU ratios for these warm team reads spanned 371×–951×, while dispatch spanned 1,568×–3,982×. These are observed ranges across three seeds, two rounds each.

## Workloads

Three previously unused seeds (774301, 774317 and 774331) independently generate each profile and initial size. Every reader receives identical histories and request schedules. Sixteen possible owners share tasks that keep their assignment across most revisions. Other revisions change task status, priority or owner. Around 9% of events withdraw a prior set. Tied priorities and task handoffs occur naturally. The profiles are synthetic approximations of usage patterns. We have no production request distribution for calibration.

| Profile | Initial events | Additional events | Task pool | Request distribution |
|---|---:|---:|---:|---|
| Team | 64, 512, 4,096 | 25% of initial size | One task per four initial events | 25% directed to an absent owner, remainder uniformly among the 16 owners |
| Dispatch | 64, 512, 4,096 | 100% of initial size | One task per two initial events | 75% directed to an absent owner. About 80% of remaining requests target the primary owner, who also receives about 80% of new assignments and handoffs |

Each mixed session starts from the raw initial events, constructs the reader and supplies eight equally sized update batches, with 1, 4, 8, 16 or 64 total reads distributed across the eight checkpoints. At one read, that request follows the final batch. Each larger count consumes a longer prefix of the same owner request list. Total session timing includes construction, all eight updates and every read. For warm lookup timing, both objects first apply every update and then serve the same 128 requests with no intervening writes. Input generation, copying the caller's starting list, answer validation and object destruction sit outside all measured intervals. Default Python garbage collection stays enabled.

Each seed/configuration has two rounds of matched timings with reversed reader order, for six pairs per profile, size and read count. A separate fixed shuffle determines trace and scenario order. The clocks measure process CPU and wall time across the complete timed block. Ratios are scan time divided by index time within a pair. Each reported cell takes the median of six paired ratios. No statistical independence is assumed between the two rounds of a single seed.

The independent oracle drops withdrawn revisions, selects the most recent surviving row per task and orders those rows to identify each owner's highest priority actionable task. It compares both readers' entire returned action objects at the initial state and after all eight update batches. All 16 possible owners and observed absent owners are checked at each checkpoint. The seed, trace SHA-256, per-action counts, exact raw nanoseconds, reader order and execution metadata are retained in observations.json.

## Reproduction

Run from this supplement directory with CPython 3.12. Set LANE to the directory containing the original lane 10 experiment.py.

```sh
PYTHONHASHSEED=0 nice -n 15 python -B replicate.py --lane "$LANE" --output fresh-observations.json
python -B summarize.py fresh-observations.json > fresh-summary.json
```

The original run added `--active-run /workspace/scratch/rumbo-twenty/run` so the driver would exit if campaign progress or worker heartbeats became stale. The driver limits itself to 18 CPU seconds and 450 wall seconds and briefly yields between scenarios. Separate processes, persistent storage, network access, simultaneous writers, log parsing, indexing memory and a cache in front of the scan fall outside these measurements.
