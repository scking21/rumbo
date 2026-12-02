# Running and recovering the conversational history trial

Use Python 3.11 or newer, NumPy, tokenizers 0.22.1 and ONNX Runtime 1.23.2. Set the following paths on the campaign machine.

```sh
repo=/workspace/rumbo-eight-hour/experiments/intent-eight-hour/coqa-history
study=/workspace/scratch/rumbo-eight-hour/coqa-history
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export PYTHONPATH=/workspace/scratch/rumbo-eight-hour/external/deps
python "$repo/fetch.py" --data-dir "$study/input" --model-dir "$study/model"
python "$repo/panel.py" verify --data "$study/input/coqa-dev-v1.0.json" --tokenizer "$study/model/tokenizer.json"
```

Use the command below to start or resume the single new worker. It locks the scratch namespace and commits one row per exact encoder token sequence. A different previous generated answer can change a dynamic input. The arm receipt records its exact dependency. The 36,750 eligible arm instances require 30,356 distinct static or supporting inputs and up to 6,188 additional dynamic generations. Their final unique count depends on actual output agreement and deduplication. Every generation in this experiment uses the fixed new reader. The preceding study's weights and outputs are outside this journal.

```sh
python -u "$repo/run.py" --data-dir "$study/input" --model-dir "$study/model" --output "$study/run"
cat "$study/run/progress.json"
```

The worker rejects incompatible resume state. The scratch SQLite database contains original generated text and token sequences for local scoring. The published receipts retain input and output hashes, actual generation steps, confidence, elapsed and CPU times. A fresh machine can reproduce the experiment by fetching the original inputs and regenerating answers. To preserve existing timing evidence, copy the frozen panel, freeze and registration into a new evidence directory and pass `--evidence` there for new runs.

```sh
python "$repo/score.py" grade --data-dir "$study/input" --database "$study/run/model.sqlite"
python "$repo/score.py" summarize
python "$repo/score.py" verify
```

The grading command checks each answer against the original CoQA evaluator and records the per-reference token overlaps, token lengths and exact-match flags. The verify command recomputes official scores, transitions, calibration cutoffs, history routing, selective decisions and story-cluster intervals from these nontext records.
