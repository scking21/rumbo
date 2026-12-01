# How much does the caller's input change the answer?

Removing a supplied scope produced two new unsupported direct reports in 23 changed inputs. Dropping the last word of a focus phrase produced one in eight. Across all 24 fictional questions, joint agreement with the original human judgments fell from 20 to 17 with scope omitted and from 20 to 19 with focus shortened. The source helper and packaged Codex helper returned identical packets on every case and condition.

## Paired results

Each input change began from the author's original question, focus, scope and source export. The joint endpoint requires the correct action, current IDs, history IDs and faithful recorded quotes. A new unsupported report is a direct report for an original gold review or no-match case that the original helper did not directly report.

| Input change | Inputs actually changed | Joint matches among changed inputs, before → after | Joint matches across all 24, before → after | Regressions / improvements | New unsupported direct reports |
|---|---:|---:|---:|---:|---|
| Remove last focus word when eligible | 8 | 8 → 7 | 20 → 19 | 1 / 0 | 1 (r22) |
| Omit supplied scope | 23 | 19 → 16 | 20 → 17 | 3 / 0 | 2 (r06, r07) |

The original helper already made one unsupported direct report (r18). Counting that case gives totals of two after focus shortening and three after scope omission. The two probes were run separately. History IDs stayed the same in every pair. [Case-level before and after](evidence/pairs.json)

| Case | What changed at the interface | Effect on the same natural question |
|---|---|---|
| r22 | Focus changed from “climbing toy label artwork” to “climbing toy label.” | Review became report. Both answers returned current item `stair` and ancestor `ladder`. Shortening removed the partial-subject warning. The author judged that the missing human source for the parent and the replacement quote's pronouns left the artwork unresolved. |
| r06 | The scope argument “Larch club” was removed. The full question still named Larch club. | No match became a report of `walk-sun`, which belongs to Alder club. |
| r07 | The scope argument “mill display” was removed. The full question still named the mill. | Review became a report of the same `binding` item. The stored choice had no scope, and the source never assigned it to the mill. |
| r21 | The scope argument “window” was removed. The question still asked about the window. | A report of `window-ribbon` became a review of both `parade-ribbon` and `window-ribbon`. The added candidate caused a new abstention on an answerable question. |

## Does direct reporting depend on the speaker label?

Nine original gold reports had exactly one evidence ID and an exact whole-user-turn quote. For each, every user turn matching that quote was relabeled assistant. Speaker roles changed in the supplied export while every word, line position and record item stayed fixed.

Six of the nine had been direct reports. All six became reviews. Three had already abstained and continued to abstain, leaving seven reviews, two no-matches and zero direct reports after relabeling. Current and history IDs stayed the same for all nine. In r09 the helper still retrieved `label-last` with ancestors `label-mid` and `label-old`. It cited the missing whole-user-turn match and changed its action to review. [Packets and source fingerprints](evidence/observations.json)

## Interpretation

The caller-input comparisons retain the original human gold because the end user's question is unchanged. They deliberately remove information supplied by the case author. The scope examples show the consequence when the caller omits a structured field even though scope is still apparent to a human from the wording. These eight focus edits and 23 scope omissions do not estimate how often real callers omit a label, select a different subject, or cause an incorrect report.

Relabeling changes the evidence for human authorization. The original report gold therefore describes the starting case only. These probes show that the six direct reports relied on role attribution in this export. The identity of the actual speaker and the authenticity or completeness of the export require independent evidence.

This post-hoc audit reused the revised candidate's 24-case holdout. The two helper surfaces are paired executions of the same underlying policy. The case count is 24. There are 81 case-condition combinations and 162 helper calls in one complete audit run. All product executions used disposable projects and an archived checkout at commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. A second clean run reproduced every CLI return, complete packet, paired score and aggregate after excluding elapsed times. The replay checks the revised patch, source data, gold file and shared scorer against their frozen hashes. [Method](METHOD.md) · [Aggregate counts and input hashes](evidence/summary.json) · [Raw CLI returns](evidence/events.jsonl)

## Replay

From the product artifact directory, with Python 3.12 and Git, choose an empty output directory and run this command. The repository must contain the pinned commit.

```sh
python -B followup/sensitivity/replay_sensitivity.py --repo ../work/main --out /tmp/rumbo-sensitivity-replay
```

Verify the delivered script, method, report, and retained evidence from the same artifact directory.

```sh
(cd followup/sensitivity && sha256sum -c SHA256SUMS)
```

[Replay script](replay_sensitivity.py) · [Checksums](SHA256SUMS)
