# Can older user messages safely fill a missing answer?

Across 165 distinct simulated dialogues, using older history only when a candidate span was spoken by the user and the user-only view selected the same text produced 86/165 exact states and 33 incorrect concrete answers. The latest-exchange baseline produced 80/165 exact and 23 incorrect concrete answers. The new rule missed the registered requirement to improve exact matches without adding incorrect concrete answers.

The rule accepted 19 of 42 possible fallbacks. Against the latest exchange it corrected 9 states and lost 3 previously correct states. A size-matched control picked by hash produced 82 exact matches. Across all uniformly chosen subsets of this size, 9.6% matched or exceeded the observed net improvement in exact matches. This last quantity is a descriptive comparison against random filtering on these cases.

| Reading rule | Exact | Incorrect concrete answers | Missed known values |
|---|---:|---:|---:|
| Latest exchange | 80 | 23 | 62 |
| Six turns | 72 | 60 | 33 |
| Unrestricted fallback | 85 | 50 | 30 |
| Fallback to a user span | 86 | 40 | 39 |
| User span plus agreement | 86 | 33 | 46 |
| Size-matched hash control | 82 | 35 | 48 |

| Annotated state | Cases | Latest exchange exact | Six turns exact | User span plus agreement exact |
|---|---:|---:|---:|---:|
| Cleared | 5 | 5 | 2 | 4 |
| Replaced | 40 | 20 | 8 | 20 |
| Retained | 40 | 1 | 13 | 8 |
| Absent | 40 | 37 | 30 | 35 |
| Introduced | 40 | 17 | 19 | 19 |

The first run made 479 distinct model calls. A separate process regenerated all decisions and 15 sampled view outputs. An independent implementation checked all 990 policy decisions against the raw rows. Only five distinct dialogues supplied a cleared value under the registered sampling plan, making that subgroup especially uncertain. The cohort uses one example per dialogue on the registered Google Schema-Guided Dialogue train shards. Any other Rumbo study using that split may overlap. Results reflect a single span-extraction model, simulated labels and deliberately sampled state types. The user-only and six-turn views contain overlapping text, so agreement cannot establish independent corroboration or permission to act.

To reproduce with the pinned ONNX model and source data, run the commands below from this folder with the study's ONNX Runtime, tokenizers and NumPy dependencies available. The output directory must be fresh for the first run.

```sh
python evaluate.py run /tmp/rumbo-history-fallback --source /path/to/pinned/sgd --model /path/to/pinned/model
python evaluate.py replay /tmp/rumbo-history-fallback --source /path/to/pinned/sgd --model /path/to/pinned/model
python check_volume.py /tmp/rumbo-history-fallback
```

[Registered protocol](PROTOCOL.md) · [Matched decisions](evidence/decisions.jsonl) · [Raw outputs](evidence/rows.jsonl) · [Summary](evidence/summary.json) · [Independent totals](evidence/volume-audit.json) · [Model replay](evidence/replay.json)
