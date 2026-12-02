# Checkpoint, replay and publication recovery

The worker and publication monitor have separate nonblocking locks. The worker writes the journal. The monitor verifies each disjoint increment before exposing its directory and posts at most one progress comment per scheduled marker on scking21/rumbo PR 86. The monitor also checks the worker lock and resumes the frozen configuration if the worker exits early.

## Paths

* The source directory is `/workspace/rumbo-eight-hour/experiments/intent-eight-hour/longitudinal`.
* The live state directory is `/workspace/scratch/rumbo-eight-hour/longitudinal`. Its `journal/` subdirectory holds the raw live receipts.
* `checkpoints/{1049,1149,1249,1349,1449,1549,1649,1750}/manifest.json` is the ready signal for each public increment. Each directory also has `events.jsonl.gz`, `example.json` and `progress.json`. Nonfinal data cutoffs are HH:46:30 UTC. Their publication slots are HH:49 UTC. The final data cutoff is 17:46:00 UTC. Its publication slot is 17:50 UTC.
* The final self-contained archive, stratified witnesses and results are in `checkpoints/1750/final/`. Its `AUDIT.json` appears only after a full replay against the restored archive. It records the publication hashes, actual full verification CPU/wall time and regenerated case count.
* The scratch `publication/outbox/` holds the Markdown bodies and remote posted/repair receipts. `publication/monitor.log` records publisher state. The durable per-checkpoint marker has the form `<!-- rumbo-eight-hour-longitudinal-20261202-1049 -->`.

## Read-only verification

Run these commands from the source directory. A checkpoint's event and seed ranges are half open. Its manifest hashes the disjoint archive and cumulative progress. The next manifest commits to the SHA-256 of its predecessor. Each increment's creation regenerates every new case, prediction, gold and metric. The verifier can repeat the regeneration.

```sh
STATE=/workspace/scratch/rumbo-eight-hour/longitudinal
python3 -B runner.py snapshot --data "$STATE/journal"
python3 -B checkpoint.py verify --root checkpoints --replay sample
python3 -B checkpoint.py verify --root checkpoints --through 1649 --replay full
python3 -B evidence.py verify --out checkpoints/1750/final --replay full
```

The sample checkpoint verifier regenerates the first complete batch in each increment and each preselected raw witness. A full replay reconstructs all original and single-turn deletion predictions. Official whole-hour anchors use 09:53:57 UTC as their origin and appear in the final standalone journal. The publication checkpoints have the separate cutoff times listed above.

## Resume

An intact journal resumes with the same run command used in the protocol. To recover a missing journal from published increments, run the following from the source directory. The destination must be new. The operation reconstructs and validates the available receipt prefix. A subsequent worker restart records the real gap up to the new observation time. Any data since the last published prefix require the original live receipts.

```sh
python3 -B checkpoint.py restore --root checkpoints --data "$STATE/journal"
python3 -B runner.py run --data "$STATE/journal" --batch-size 960 --duty 0.35 --period-seconds 60
```

To re-arm the authorized publisher on the original machine, use the canonical source copy and the existing state directory. An existing owner rejects a duplicate. The fixed hard stop is 17:53:45 UTC on December 2, 2026. The PR number, branch and dates are fixed in the source. The monitor uses the configured GitHub CLI identity.

```sh
SOURCE=/workspace/rumbo-eight-hour/experiments/intent-eight-hour/longitudinal
STATE=/workspace/scratch/rumbo-eight-hour/longitudinal
cp "$SOURCE/publish_monitor.py" "$STATE/publish_monitor.py"
nohup setsid nice -n 10 python3 -B "$STATE/publish_monitor.py" --source "$SOURCE" --state "$STATE" </dev/null >"$STATE/publisher.log" 2>&1 &
```

A posted receipt stores the observed comment URL, exact marker and body checksum. For a permanent authentication or target error, the monitor writes `publication/outbox/HHMM.repair.json` and leaves the exact authorized comment in `publication/outbox/HHMM.md`. The reporting owner checks the target PR for the marker, publishes that body through the authorized connector only if absent, and records its URL. Transient network failures receive bounded retries. Publishing evidence files and running subsequent measurements continue independently of the GitHub account state.
