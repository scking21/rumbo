# Recovering the fields a user asked to revise

A classifier given the current user turn recovered the exact set of annotated calendar-update fields on **884 of 982 turns (90.0%)** in 693 SMCalFlow validation dialogues. Adding the two preceding exchanges recovered **890 (90.6%)**. History corrected 14 predictions and spoiled eight. The paired difference was **+0.61 percentage points** with a 95% dialogue-cluster bootstrap interval of **−0.21 to +1.45**. These results support current-turn wording as a strong baseline for this field vocabulary. They leave the gain from history uncertain. [Registered protocol and code](https://github.com/scking21/rumbo/tree/b0266f6e6c5fe85c57cb348b6a1e59a749ff1f52/experiments/intent-eight-hour/steering-scope/external-revisions) · [All outcomes](evidence/validation-summary.json)

| Input and method | Exact field sets / 982 | Exact accuracy | Extra fields | Missed fields |
|---|---:|---:|---:|---:|
| Most frequent training field set | 405 | 41.2% | 511 | 588 |
| Every field matching a broad textual cue | 468 | 47.7% | 239 | 395 |
| Previous exchanges alone, supervised | 315 | 32.1% | 176 | 713 |
| Current user turn, supervised | 884 | 90.0% | 32 | 88 |
| Current user turn and previous exchanges, supervised | 890 | 90.6% | 30 | 82 |

The source pairs crowdwritten dialogue with human-annotated symbolic programs. The task begins on a later turn whose program identifies a supported revision or update. The forecaster receives only words available through the focal user turn. A prediction is exact if it contains every direct field supplied to the program's update or new-constraint argument and excludes every other field. The eight supported keys are attendees, duration, end, all-day status, location, availability status, start and subject. The supervised models share one training cohort and fixed logistic-regression settings. They have separate vocabularies for the current utterance and speaker-marked history. [Definition and exclusions](PROTOCOL.md) · [Dataset paper, §6](https://aclanthology.org/2020.tacl-1.36/)

## When the same request identifies and changes an event

In **269 of 982** primary turns, the program used at least one explicit event field in its locator expression that it omitted from its target fields. Across 284 such row-field pairs, the current-only and joint models each incorrectly predicted **3 (1.1%)**. The broad mention rule incorrectly predicted **36 (12.7%)**, affecting 35 turns. The joint and current-only models recovered the complete target set on 242 and 240 of the 269 turns. A policy that rarely predicts anything also scores well on locator intrusions alone. For example, the majority baseline included just one locator-only field and recovered only 138 complete target sets on these turns. Many locator fields can be inferred through reference or expressed through a wrapper. The 269 turns cover only explicit named keys our extractor can observe. [Row-level fields and predictions](evidence/validation-predictions.jsonl)

The registered sample gives three ways this distinction appears in actual programs. A user moved an art-therapy appointment to the morning and another delayed a hockey game until the evening. In both cases the title selected the appointment and only its start changed. A third user extended a dance appointment to a particular finishing time. Its title selected the event and its end was the only target. Both supervised models recovered the end, while surface triggers also suggested duration, location and start. The word for a room appeared inside the activity name. These examples come from the first three hash-selected cross-scope cases. [Sample IDs](evidence/audit-ids.json) · [Per-turn record](evidence/validation-predictions.jsonl)

For an exploratory error illustration, we examined the lowest salted-hash turn on which the joint model predicted a locator-only field. In `c4e474fb-4f6c-4182-b688-604f6d1a9fdf`, turn 2, the prior request concerned guest removal. The next wording could also be read as a request to change attendance. The annotated program locates the event by attendee and sets a new subject containing words about removing that person. Both classifiers returned attendees. This example exposes an ambiguity between the crowdwritten turn and the annotator's chosen interpretation. Neither the reference nor the classifier establishes what a real user would authorize. [Classification record](evidence/validation-predictions.jsonl)

## Population and independent checks

The official validation archive contained 3,646 dialogues and 14,751 turns. Of 10,284 later, non-skipped turns, 1,884 contained a candidate operator and 1,691 met the structural rules. The 193 exclusions comprised 161 unsupported target constructors, six unsupported target-field structures, and 26 unsupported outer structures. The training archive supplied 15,295 eligible turns from the 32,593 source dialogues. No dialogue ID crossed splits. The source release was pinned before validation was downloaded. [Source archive and schema](https://github.com/microsoft/task_oriented_dialogue_as_dataflow_synthesis/tree/bbd16fe69687b1052a7b5937ee7d20b641f2e642/datasets/SMCalFlow-2.0) · [Flow counts](evidence/validation-summary.json)

| Program scope or diagnostic | Turns | Current-only exact | Current and history exact |
|---|---:|---:|---:|
| Direct event update | 784 | 706 | 712 |
| Explicit revision of an update intent | 198 | 178 | 178 |
| Explicit revision of a query intent (separate) | 6 | 5 | 5 |
| Revision of an unspecified event constraint (separate) | 703 | 625 | 629 |
| Primary updates with several target fields | 75 | 50 | 49 |
| Primary updates with clean execution and references | 26 | 22 | 24 |
| Primary updates with an exception and correct references | 848 | 761 | 764 |
| Primary updates with unverified/incorrect references | 108 | 101 | 102 |

Multi-field requests were harder. In one sampled update the program set both start and end when the user provided two appointment times, while both supervised models predicted only start. In another, the source encoded a duration along with both endpoints and both models omitted duration. For the joint model, the primary cohort included only one positive all-day target and ten availability-status targets, which limits conclusions about these fields. Only six validation turns in three dialogues qualified as explicit query revisions. The 703 generic revisions can include search refinement, event creation or another intent. Pooling them with updates would change what the number measures. [Sample IDs](evidence/audit-ids.json) · [Counts by field and scope](evidence/validation-summary.json)

The six prespecified audit strata yielded 15 distinct turns after overlap. A second decoder read the compact 2.0 program and independently extracted the update/new keys. It agreed with the named-program decoder on **15/15**. Inspection of the sampled user turns and programs confirmed field-role distinctions, including the explicitly query-scoped cases. Both serializations derive from the same annotation. The check tests extraction consistency and cannot establish the annotator's intended reading independently. Only 26 of the 982 update programs had both clean execution and correct references. The outcome measures the annotation of a proposed field change, without measuring completed calendar writes, all intended values, or authorization. [Audit records](evidence/compact-audit.json) · [Oracle schema](https://github.com/microsoft/task_oriented_dialogue_as_dataflow_synthesis/blob/bbd16fe69687b1052a7b5937ee7d20b641f2e642/src/dataflow/core/dialogue.py)

## Replay

From this directory, use Python 3.12 with scikit-learn 1.8.0, NumPy 2.3.5 and SciPy 1.17.0. Paths below let the release archives and replay outputs stay outside the repository. Both ZIPs are checked against their pinned Git blob IDs. A fresh download, model fit, bootstrap and audit reproduced all four evidence files byte for byte.

```bash
export OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
run_dir=$(mktemp -d)
python evaluate.py --cache "$run_dir/input" --out "$run_dir/output" --split valid
python audit.py --cache "$run_dir/input" --out "$run_dir/output"
diff -rq evidence "$run_dir/output"
sha256sum -c SHA256SUMS
```

The aggregate JSON reports each per-field entry as true positives, false positives, and false negatives. Within the paired contrast, the frozen JSON key `history_only_wins` counts turns correct only for the **joint** model in its comparison with current-only. The standalone history-only baseline appears separately. The row-level evidence contains dialogue/turn identifiers, field labels and predictions. The research code may be reused under the repository license. Case IDs, source-derived fields and case-level adaptations credit Microsoft/Semantic Machines, *Task-Oriented Dialogue as Dataflow Synthesis*, under CC BY-SA 4.0. [Data licensing](https://github.com/microsoft/task_oriented_dialogue_as_dataflow_synthesis/blob/bbd16fe69687b1052a7b5937ee7d20b641f2e642/README.md) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
