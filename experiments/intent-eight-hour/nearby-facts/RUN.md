# Inspecting and resuming this experiment

The registration was read back at commit `cba75e378626eed93e09a15a46dbd0c65f21f342` before inference started. The frozen manifest contains 6,059 arm instances across 993 clean originals, 2,533 authored additions and 2,533 ordinary controls. Repeated question/passage pairs reduce these to **6,032 unique calls**. The worker uses a nonblocking exclusive lock, writes one durable SQLite row per unique input, refreshes `progress.json` after each original question, and appends receipts to `checkpoints.jsonl` every 25 original questions. The checkpoint and log are in scratch. Completed calls survive a process interruption. The runner verifies the acquired inputs, registered manifest and its own identity before reusing rows. Session clocks exclude downtime across restarts. The sum of retained call times measures ONNX inference only. The campaign deadline is December 2, 2026, 17:53:57 UTC.

From the workspace, inspect the live receipt and the exact completed-call count, which can advance during a question.

```sh
repo=/workspace/rumbo-eight-hour/experiments/intent-eight-hour
study=/workspace/scratch/rumbo-eight-hour/nearby-facts
cat "$study/run/progress.json"
python -c 'import sqlite3,sys; print(sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True).execute("SELECT COUNT(*) FROM predicted").fetchone()[0])' "$study/run/results.sqlite"
```

On the campaign workspace the following command resumes the **existing** SQLite journal. Set the environment the same way for every Python command below. A lock error means that the current owner is still working.

```sh
repo=/workspace/rumbo-eight-hour/experiments/intent-eight-hour
study=/workspace/scratch/rumbo-eight-hour/nearby-facts
cache=/workspace/scratch/rumbo-eight-hour/answerability/input
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/workspace/scratch/rumbo-eight-hour/external/deps
python -u "$repo/nearby-facts/run.py" --inputs "$study/input" --cache "$cache" --output "$study/run"
```

For a clean-room replay use a new output directory. Fetch the three public JSON files with the experiment downloader and the pinned public ONNX weights and tokenizer with the sibling experiment's downloader. Both use SHA-256 checks. The frozen population can be reconstructed from original sources and the earlier cohort's published IDs and paragraph hashes. Copying the scratch SQLite receipt when an owner is down allows a different machine to resume recorded calls. On a new machine with only Git and the public data, a full inference replay is possible; progress that existed only in a lost scratch database cannot be recovered. The final public non-text predictions permit rescoring. The validated environment uses Python, NumPy, ONNX Runtime 1.23.2 and tokenizers 0.22.1.

```sh
python "$repo/nearby-facts/panel.py" fetch --inputs "$study/input"
python "$repo/answerability/fetch.py" --cache "$cache"
python "$repo/nearby-facts/panel.py" verify --inputs "$study/input" --cache "$cache"
python "$repo/nearby-facts/characterize.py" --inputs "$study/input" --earlier-source "$cache/dev-v2.0.json"
```

After completion, export source-backed scores and reproduce paired differences, calibration and confidence intervals.

```sh
python "$repo/nearby-facts/score.py" export --inputs "$study/input" --database "$study/run/results.sqlite"
python "$repo/nearby-facts/score.py" summarize
python "$repo/nearby-facts/score.py" verify
python "$repo/nearby-facts/score.py" verify-inputs --inputs "$study/input"
```

The verify-inputs command rebuilds all per-arm scores from downloaded source text and the public offsets and margins. It requires neither the scratch SQLite journal nor model weights. An independently rerun model has different clock measurements, so produce a separate evidence directory for new timing and prediction files. To work there, copy the published `panel.jsonl` and `freeze.json` into the new evidence directory and supply `--evidence` to the runner and scorer.
