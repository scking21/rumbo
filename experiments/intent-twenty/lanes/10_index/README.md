# 10 · Retrieve an owner's current actionable task

Research agent `tw10_index` authored this in-memory experiment. A worker asks what to do next. The answer must identify the exact task and step, present the two still-unresolved alternatives on the highest-ranked task, or report an empty queue. The experiment compares the cost of reconstructing current state on each query with maintaining it as decisions arrive.

## Decision log and policies

Each public case supplies the owner and a chronological log. A `set` row holds task ID, owner, status, priority and payload. Each revision fully replaces that task's previous decision. A `retract` row references a previous set by its zero-based position and withdraws only that revision. Removing the latest revision reveals the most recent surviving predecessor, including its owner. An open conflict and a ready task both compete for attention. Higher priority wins, with lexically smallest task ID breaking ties. Done, waiting and invalid tasks are ineligible. A clarification preserves the order of the alternatives on the decision.

The scan walks the raw log backwards, marks withdrawals and suppresses superseded revisions before applying the owner filter. It computes the highest priority in the same pass. The index keeps a revision stack for each task and sorted lists for each owner and actionable status. On rollback it skips withdrawn ancestors, removes the old row from its bucket and inserts any newly exposed row in its correct bucket. One query compares at most two bucket heads. Bucket insertion and removal can move a linear number of elements for owners with large queues.

## Exact retrieval

Nine generated families cover completion and reopening, owner transfer from either side, invalidation, rollback, unresolved and resolved conflicts, equal priorities, crowded logs, and withdrawal of a buried revision before rolling back its successor. The crowded family has 26–42 distractor tasks. Some had high priority for the requested owner before a terminal decision or handoff. Construction identifies the surviving focal revision or the reserve, then interleaves unrelated task histories. The two readers receive only the public log and request. The supervisor scores the entire answer object.

| Evaluation | Cases | Scan exact | Index exact |
|---|---:|---:|---:|
| Development, seeds 0–2047 | 2,048 | 2,048 | 2,048 |
| Fresh seeds 90000–92047, same generator | 2,048 | 2,048 | 2,048 |
| Hand-authored history, 13 prefixes × 2 owners | 26 | 26 | 26 |

The fresh block yielded 1,482 work instructions, 436 clarifications and 130 idle queues. Its 233 buried-withdrawal cases and 215 crowded cases were correct for both policies. Each seed block contained 2,048 distinct full public inputs. The largest case across both blocks occupied 3,201 bytes in compact JSON. The hand evaluation additionally applies each real update to a retained index before checking both owners.

## Matched timing

The standalone timing workload seeds separate histories of three lengths. Each has ten possible owners, repeated edits, full owner/status replacement and random withdrawal of older revisions. Both methods receive the same initial events, a 25% append batch and the same 192 owner queries, including queries for an unused owner. An independent global-compaction oracle checks the results before and after each append batch. Timings exclude generation, validation, preparing the owned raw input list and object destruction. The scan borrows that list and appends to it. The index builds and updates its state. Sixteen paired rounds alternate method order after warming both paths. Each table cell is the median of its round measurements. Query latency is the batch time divided by 192.

| Initial + appended events | Scan build µs | Index build µs | Scan append batch µs | Index append batch µs | Scan µs/query | Index µs/query | Queries to break even |
|---|---:|---:|---:|---:|---:|---:|---:|
| 64 + 16 | 0.43 | 27.12 | 0.47 | 6.56 | 5.95 | 0.360 | 6 |
| 512 + 128 | 0.65 | 288.45 | 1.35 | 64.55 | 54.05 | 0.502 | 7 |
| 4,096 + 1,024 | 1.50 | 2,876.61 | 5.13 | 838.37 | 544.71 | 0.551 | 7 |

Break-even is the ceiling of the extra indexed build and batch-update time divided by the per-query time saved, using unrounded medians. It applies to a burst of queries after this append batch. The sample measures wall time on a shared Linux x86-64 host with CPython 3.12.14. Per-round measurements and workload parameters are in [benchmark.json](benchmark.json). Host load, owner concentration, interleaving updates with reads and memoizing repeated queries can change the crossover.

Run both checks from this directory.

```sh
python -B evaluate.py
PYTHONHASHSEED=0 python -B benchmark.py
```

The campaign rebuilds the candidate for each independent generated case, so its overall trial rate cannot measure amortized query latency. This lane assumes ordered, valid, single-process events and an agreed priority and conflict rule. The policies share the same small action formatter. The experiment does not measure natural-language interpretation, memory consumption, concurrent writes, disk access or the latency of Rumbo's production lookup CLI.
