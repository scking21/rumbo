# Recovery and reproduction

The prospective input panel and decision rules are published at `3ad9b8ebdb79984b20e339c7b52d2845b64384ae`. The five raw files at that revision were checked against local SHA-256 hashes before the first new model call. The campaign ends December 2, 2026, at 17:53:57 UTC. The study worker uses a separate scratch directory and dedicated prediction database. [GitHub seal](https://github.com/scking21/rumbo/commit/3ad9b8ebdb79984b20e339c7b52d2845b64384ae) · [Frozen input counts](evidence/freeze.json)

The source frame contains 778 original questions, with 139 calibration and 639 held-out roots. The more tightly matched presentation contains 136 calibration and 610 held-out roots. The two presentations share questions, full passages and single sentences. Together they require 12,409 distinct question/passage inferences. Source inputs and model weights remain in their existing caches. On the campaign machine, set the following variables in Bash.

```sh
repo=/workspace/rumbo-eight-hour/experiments/intent-eight-hour
study=/workspace/scratch/rumbo-eight-hour/nearby-verification
data=/workspace/scratch/rumbo-eight-hour/nearby-facts/input
cache=/workspace/scratch/rumbo-eight-hour/answerability/input
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/workspace/scratch/rumbo-eight-hour/external/deps
```

To check progress, read the last completed-root receipt and then count all committed inferences. The count can advance before a whole question's receipt is written.

```sh
cat "$study/run/progress.json"
python -c 'import sqlite3,sys; print(sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True).execute("SELECT COUNT(*) FROM predictions").fetchone()[0])' "$study/run/inference.sqlite"
```

The command below resumes the existing journal. An exclusive nonblocking lock prevents a second owner. Each prediction is committed as soon as its logits have been converted to a span and margin. The runner verifies every reconstructed input and rejects model, runtime, policy or execution-code mismatches on recovery.

```sh
python -u "$repo/nearby-verification/run.py" --inputs "$data" --cache "$cache" --output "$study/run"
```

For a fresh-machine replay, use Python 3.11 or newer, NumPy, ONNX Runtime 1.23.2 and tokenizers 0.22.1. Download the public datasets, weights and tokenizer using the checksum-verified sibling downloaders and rebuild the input manifest.

```sh
python "$repo/nearby-facts/panel.py" fetch --inputs "$data"
python "$repo/answerability/fetch.py" --cache "$cache"
python "$repo/nearby-verification/panel.py" verify --inputs "$data" --tokenizer "$cache/tokenizer.json"
```

For an independent full inference replay, copy the published `evidence/freeze.json` and `evidence/panel.jsonl` into a new evidence directory. Run `run.py` with a new `--output` path and `--evidence` pointing at that directory. New clock measurements will differ. The study's published raw model outputs contain offsets and margins for rescoring without repeat inference.

Once `evidence/predictions.jsonl` exists, the following commands reconstruct the policy, fit its coverage control using the 417 sorted calibration-arm decisions and rescore held-out outputs. Both scoring implementations read original source text only during replay. The separate audit implements voting, coverage selection, accepted-answer scoring and added-sentence attribution without importing the policy or main scorer.

```sh
python "$repo/nearby-verification/score.py" export --inputs "$data" --tokenizer "$cache/tokenizer.json"
python "$repo/nearby-verification/score.py" verify --inputs "$data" --tokenizer "$cache/tokenizer.json"
python "$repo/nearby-verification/audit.py" --inputs "$data" --tokenizer "$cache/tokenizer.json" --write
python "$repo/nearby-verification/audit.py" --inputs "$data" --tokenizer "$cache/tokenizer.json"
python "$repo/nearby-verification/availability.py" --inputs "$data" --tokenizer "$cache/tokenizer.json"
```
