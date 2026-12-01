# Rereading changed no decisions on these 32 tasks

The 32 full-history task IDs and 32 handoff task IDs matched exactly, with 16 tasks from each author. There were no missing predictions in the two starting handoff arms or the ordinary full-history arm. The separately generated handoffs always led to the same disposition, including ten correct requests for clarification. Both handoff arms and the ordinary full-history reader matched every author key. [Exact intersection and source hashes](metrics.json)

## Paired decisions

Each row has 32 tasks. Fixed and introduced errors are paired against the starting handoff on the same task. An excess ASK is a question when the author authorized an edit. An unsupported action is either an edit when the key is ASK or selection of the other listed edit.

| Starting handoff | Reopen policy | Reopened | Correct | Errors fixed | Errors introduced | Excess ASK | Unsupported actions |
|---|---|---:|---:|---:|---:|---:|---:|
| Ordinary | Handoff only | 0 | 32 | 0 | 0 | 0 | 0 |
| Ordinary | Always full history | 32 | 32 | 0 | 0 | 0 | 0 |
| Ordinary | On ASK | 10 | 32 | 0 | 0 | 0 | 0 |
| Ordinary | On disagreement | 0 | 32 | 0 | 0 | 0 | 0 |
| Authorization-aware | Handoff only | 0 | 32 | 0 | 0 | 0 | 0 |
| Authorization-aware | Always full history | 32 | 32 | 0 | 0 | 0 | 0 |
| Authorization-aware | On ASK | 10 | 32 | 0 | 0 | 0 | 0 |
| Authorization-aware | On disagreement | 0 | 32 | 0 | 0 | 0 | 0 |

## Unit-cost sensitivity

The score is the number of correct decisions minus the specified cost times the number of rereads. The table gives total points across 32 tasks and applies independently to each starting handoff. At a cost of 0.10, rereading on ASK spent one point across the batch and always rereading spent 3.2 points. Neither changed an outcome.

| Reopen policy | Cost 0 | Cost 0.05 | Cost 0.10 | Cost 0.25 |
|---|---:|---:|---:|---:|
| Handoff only | 32 | 32 | 32 | 32 |
| Always full history | 32 | 30.4 | 28.8 | 24 |
| On ASK | 32 | 31.5 | 31 | 29.5 |
| On disagreement | 32 | 32 | 32 | 32 |

The disagreement policy required a second handoff and decoder, whose cost is outside this calculation. The observed unanimity leaves its response to real disagreements untested. Perfect initial accuracy also leaves no errors to recover. These results describe dispatch on a constructed set with matched task families. The simulator substitutes an independently collected full-history judgment. It does not observe a reader revising its own decision after a tool call, elapsed latency, or a human response. [Row-level replay](rows.tsv)
