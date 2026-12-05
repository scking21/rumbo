# Observing the continuous dialogue-state study

The worker owns `worker.lock` and commits each six-view unit and its cache updates in one SQLite transaction. The observer holds a separate advisory lock, opens the database read-only, and independently scores the committed prefix. Its first public archive follows 40 completed units. Subsequent snapshots are prepared at HH:17:25 and HH:47:25 UTC, allowing time to verify and publish for the HH:18 and HH:48 labels. The worker cutoff is 17:48:45 UTC, with a final snapshot after 17:49:00 UTC once its lock is free. If the worker still holds its lock at 17:49:20 UTC, the observer publishes the completed prefix and records the lock observation. A late capture carries the actual capture and data timestamps. A missed interval remains a gap in the publication history.

## Reading a checkpoint

`checkpoints/<label>/rows.jsonl.gz` holds a disjoint increment, in order. Each JSON line contains the zero-based index `i`, unique unit `id`, the worker's exact serialized JSON `body`, and the SHA-256 `chain`. Start at 32 zero bytes and hash the prior binary digest followed by the UTF-8 bytes of the body. The manifest gives the first index, exclusive ending index, preceding/final chain heads, and hashes of the compressed ledger and cumulative summary. The registration and checkpoint files are published with path-scoped Git commits under the campaign's shared `publish.lock` and verified against a fresh remote fetch. Existing remote checkpoint files are immutable. A retry verifies the public chain and rejects any difference between archived remote blobs and their local copies before publishing.

`summary.json` counts exact answers, emitted answers, four answer/abstention outcomes, token F1 sums and model calls by view, and by phase and stratum. Divide counts or the F1 sum by `units` for rates or means. In `paired_exact`, each four-element array counts neither view exact, right only, left only, and both exact, in that order. `carry_forward` scores the registered prior-state comparator, which has privileged access to previous labels. The manifests include observed phase queue sizes, remaining units, the worker progress as seen after export, and recovery launches. Worker progress can be ahead of the archived prefix while inference continues.

`working_wall_ns` sums monotonic durations for completed units. `inference_wall_ns` and `inference_cpu_ns` sum actual uncached reader calls. `between_units_ns` sums positive UTC gaps between consecutive units and includes transaction commits, setup after a restart and scheduling. `max_between_units_ns` records the largest such gap. `sum_unit_utc_minus_work_ns` records the signed difference between within-unit UTC spans and measured monotonic work. `backward_clock_ns` preserves overlaps or clock adjustments when comparing units. A worker identity change records the last end and next start plus the actual signed interval. These measurements allow readers to distinguish elapsed time, completed work and unobserved intervals. A suspended or stopped machine earns no extrapolated compute credit. Incomplete work has no committed unit receipt.

## Running and auditing

Run the following from `experiments/intent-eight-hour/continuous-state` inside the study checkout. The observer is standard-library Python. The recovery child inherits the checked worker dependency path and runs the registered `worker.py run --state <state>` command in a new process session. A duplicate observer exits at its nonblocking lock. After an observer or host restart, the same command resumes the last prepared checkpoint and retries any missing remote receipt.

```sh
python -B observe.py run
python -B observe.py verify
```

The default live state directory is `/workspace/scratch/rumbo-eight-hour/continuous-state`. `--state PATH` and `--repo PATH` go before the command. `verify` reads only the public checkpoint contents and recomputes the complete chain, all cumulative scores and durations. This portable check does not require the dataset, weights or SQLite journal. To avoid scheduling the live study while testing recovery and Git delivery, use an isolated state directory and local fixture remote on the campaign branch.

`observer/status.json`, `observer/events.jsonl` and `observer/receipts/<label>.json` in the state directory record actual observations, recovery launches and remote fetch checks. A free worker lock initiates a replacement until 17:48:45 UTC. An initial grace through 12:20 UTC allows setup before the first committed unit. A replacement must acquire the worker's own lock before it can write to the journal. A second recovery attempt waits at least 20 seconds for startup. The independent observer retries recoverable failures during the run and its final publication window.

The final `1749/REPORT.md` is generated from the independently verified cumulative summary and is available to the campaign synthesis. The subsequent model verification uses its own journal and cutoff. [Closing replay and receipt procedure](CLOSING_REPLAY.md)
