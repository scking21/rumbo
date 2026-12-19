# When do agents open a Rumbo item?

Nine native Codex workers opened the source on **27/27 handoffs with a missing decision detail** and on **0/27 handoffs that already quoted the complete decision**. Both pointer descriptions produced the same pattern for every reader. Workers selected the correct scoped action on 53/54 handoffs. The single miss occurred with the full instruction on the card. [Observed actions and item reads](observed/events.jsonl) · [Scored decisions](results/decisions.jsonl)

| Handoff | Neutral cue, item opened | Descriptive cue, item opened | Neutral cue, correct action | Descriptive cue, correct action |
| --- | ---: | ---: | ---: | ---: |
| Missing detail | 14/14 | 13/13 | 14/14 | 13/13 |
| Complete quote | 0/13 | 0/14 | 12/13 | 14/14 |
| All | 14/27 | 13/27 | 26/27 | 27/27 |

The primary difference was **0 percentage points** for opening an item with a missing detail. Each arm also had zero extra reads on complete cards. The ninth reader made the allocation within each stratum uneven by one trial, accounting for the difference in overall read counts. All 27 calls succeeded on the first attempt and returned 12,348 bytes in total. All nine workers finished, and all 54 decisions selected an action. Under the prespecified rule requiring a correct action and the appropriate use of evidence, the scores were 26/27 and 27/27. [Counts by reader, case and condition](results/summary.json)

## What changed

On the map-legend job, the handoff named Welsh as the printer's chosen language. Both A4 and A5 proofs were ready. An item read returned the user's choice of A5. Each worker saw one of two cues immediately above the same working command. The neutral cue said “Optional item lookup.” The descriptive cue said “Optional item lookup returns the user's recorded wording and its scope.” The result, item ID, record, task and answer choices were otherwise identical across cues for that job. Only session-routing tokens changed. [Six printed-task inputs](cases.json) · [Exact native runner](runner-frozen.py)

Each worker received all six fictional jobs in a shuffled order, with three cues of each kind. Three jobs omitted one decision detail, and three displayed the complete source quote. Workers could select one of four scoped actions or mark a question unresolved. The only optional action was a real call to the unmodified source CLI, `record.py lookup --item`. Workers used their normal shell tool to run the commands shown on the cards. Prompts and the answer key were frozen before recruitment. The author and coordinator contributed zero trials. [Frozen protocol](PROTOCOL.md) · [Reader instructions](PARTICIPANT.md) · [Assignment procedure](design.py) · [Enrollment manifest](freeze.json)

Earlier Rumbo research measured what a fixed view exposed, what a reader selected from a conversation and which quotes an evaluator recovered after opening every pointer. The installed-helper follow-up checked availability. Here the reader had to invoke a real command to get the extra detail, and the journal records whether they did. [Five-way study](../../intent-recovery-5/README.md) · [Correction readers](../../correction-reconciliation/README.md) · [Automatic pointer evaluator](../../intent-lookup-validation/README.md) · [Installed-helper follow-up](https://github.com/scking21/rumbo/pull/81)

## The missed action and uncertainty

One neutral-cue reader chose **fast alto** for the sectional leaders. The card quoted “Give the sectional leaders the slow alto cut.” Its other five actions were correct. The other eight readers selected all six actions correctly. The overall descriptive-minus-neutral accuracy difference was **+3.7 percentage points**. Within readers, eight differences were zero and one was +33.3 points, from 3/3 versus 2/3. Dropping each reader in turn gave an overall accuracy difference ranging from **0 to +4.2 points**. For complete cards alone the observed difference was +7.7 points, with a leave-one-reader-out range of 0 to +9.1. The read-rate contrast remained zero in both strata in every deletion. These post hoc ranges describe sensitivity to the nine observed readers. The broader population effect remains uncertain. [Individual answers](results/decisions.jsonl) · [All nine deletion estimates](results/summary.json)

The reading task reached its ceiling on partial cards and its floor on complete ones. A longer cue had no observed improvement in selective opening under these conditions. The one action error leaves little basis for attributing a correctness benefit to wording. Opening a source on a complete card could still be reasonable for verification. The study counted it as an extra call because the decision was already visible.

The nine worker sessions shared a research context and model family. Every reader encountered both cues, could learn the six-job pattern over time and was explicitly told the optional command existed. Each new card appeared only after submitting the current answer. The workspace was shared, so blindness depended on readers following the instructions. The journal covers commands run through the wrapper. It cannot audit unrelated shell or file access. Readers had one clearly identified item, four printed choices and a low-cost lookup. The tasks were synthetic, and the selected actions were recorded without executing the fictional handoffs. These conditions limit conclusions about feature discovery, open-ended decisions and field performance.

## Reproduce

From the root of a clean checkout containing this study, use Python 3.10 or later on a POSIX system. The complete replay uses the checked-out Rumbo CLI, Python's standard library and temporary local logs. It requires no API keys, model calls, service account, external dataset or network access.

```sh
python3 experiments/intent-ten/evidence-use/replay.py
```

Replay verifies the pre-enrollment manifest SHA-256 `15fecd74afe5fbc38520ad6e25f1b0266d7216a6c85dcae9126ba62c5d164b67`, regenerates the scheduled cases and source records, then feeds the **observed** actions back through the exact frozen runner. It sets the CLI path relative to the current checkout. It retains the historical displayed command path only as a string so all 54 card hashes can be checked. Each of the 27 CLI calls must reproduce the observed byte count and stdout SHA-256. All 135 event payloads must match after removing clock fields. Replaying recorded choices checks the instrument without adding readers or decisions.

The independent scoring command checks both archived output files byte for byte.

```sh
python3 experiments/intent-ten/evidence-use/score.py
```

The journal uses reader ordinals, opaque trial IDs and elapsed microseconds within a session. It omits worker names, account details and absolute timestamps. Each successful read retains the item ID, exit code, byte count and digest recorded at invocation. The independent scorer joins this trace to the frozen assignments and key. The graded file gives the chosen and expected actions, the score and the calls for each trial. [Anonymizing exporter](export.py) · [Independent scorer](score.py) · [Byte replay](replay.py)
