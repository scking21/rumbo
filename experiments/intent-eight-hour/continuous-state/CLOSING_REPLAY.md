# Closing verification of dialogue-state model outputs

At 17:48:25 UTC on December 2, 2026, a separate process begins loading the pinned model and tokenizer and reconstructing the official test frame from verified source blobs. This overlaps the final 20 seconds of the main worker's scheduled interval. The closing process uses a read-only SQLite connection and leaves the original worker, cache, scores and journal untouched. All closing-model inference is freshly executed on CPU.

The verifier reads one consistent transaction, hashes every source row from genesis, checks contiguous unique IDs, and matches the final row to the worker's committed progress. It also checks the latest available remote checkpoint chain head within that prefix and records the commit. If the active worker closes after the first pin, the verifier checks its closed prefix before taking another case. Source/model loading, prefix verification and each model call carry actual timestamps. Setup or read-only checks may overlap the main process and their durations must be reported separately.

Within each observed phase and state-change stratum, order distinct cases by SHA-256 of `closing-replay-v1|` followed by the unit ID. Take the next case from each nonempty group in lexicographic group order, then repeat. Previously sampled IDs from the study's published replay evidence, the isolated rehearsal journals, and this invocation's attempted cases are excluded. Resuming the same directory excludes every previously opened case, even a partially verified one. When the eligible queue is exhausted the verifier records that outcome and finishes.

For each selected case the verifier rederives the frame index, dialogue, state transition, settled flag, previous-value comparator, six input views and gold aliases. It reconstructs each question and context from source and checks their hash, dropped turns, span offsets and answerability. Each view receives fresh inference, including views whose original reading was cached. The verifier compares the raw no-answer margin to within 0.00001, checks the exact-match and partial-token-F1 scores using a separate scorer, and records the model's actual and reference fields. It shares the registered view constructor and frozen reader implementation with the original execution. Agreement measures reproducibility over the sampled cases.

The verifier dispatches until one second before 17:53:34 UTC to allow the active call to return. The reader has a native process alarm and a separate supervising process enforces the same 17:53:34 UTC ceiling. There is no intentional pause between cases. A model call with a dispatch record and no completion record remains unresolved. A partly verified case contributes its completed calls and enters the six-view count only after all six outputs return. A returned mismatch remains in the evidence. The final receipt is due by 17:53:40 UTC for the eighth report and the campaign deadline is 17:53:57 UTC.

## Where to find the receipts

The main worker's measured results appear in [its final checkpoint report](checkpoints/1749/REPORT.md). The regular publisher verifies that report against the cumulative score and the six views and their outcome counts are available from [the cumulative summary](checkpoints/1749/summary.json). Each view table in the report separates correct answers, correct reviews, unsupported answers, wrong values and reviews on settled slots.

The closing supervisor holds `closing-replay/owner.lock` under `/workspace/scratch/rumbo-eight-hour/continuous-state`. The model child also takes a reader lock before consuming source inputs. `armed.json` contains the schedule and implementation hash. `events.jsonl` is an append-only, hash-chained account of preparation, source pins, selected cases, dispatches, complete model outputs and timing. Each recorded event is flushed and synchronized before the next one. `progress.json` publishes a checked local summary during execution. `receipt.json` is the final checked summary, with actual CPU/wall durations, source pins, process identities, completed and partial cases, mismatches, maximum observed intercall gap, and any unresolved dispatches. No duration is inferred from waiting for the scheduled start.

At 17:49:12 UTC the supervisor may publish a verified early tranche to `evidence/closing-replay-early.json`. Its independent publisher uses a nonblocking campaign publication lock, an isolated Git index, a normal fast-forward push and a remote blob readback. It skips delivery when the regular publisher holds the lock or when there is insufficient time. The optional process is bounded at 17:49:38 UTC. After that point the closing verifier writes only its local evidence, which the reporting owner can attach or link in the last update. The original finalizer retains its freeze and GitHub/CI readback schedule.

From this directory, the production command arms one scheduled owner. The rehearsal command runs on a fresh local directory, reads real committed inputs and skips public writes. A portable audit recomputes the verification journal and all receipt counts from scratch.

```sh
python -B closing_replay.py arm
python -B closing_replay.py dry-run --seconds 28
python -B closing_replay.py audit --out /workspace/scratch/rumbo-eight-hour/continuous-state/closing-replay
```
