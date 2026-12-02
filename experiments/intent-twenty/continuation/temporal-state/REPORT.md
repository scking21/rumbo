# When a reported change authorizes an edit

The candidate chose the correct action on **21,014,599 of 21,615,360 seeded cases (97.22%)**. The contextual baseline reached 76.39% and the latest-mentioned baseline reached 20.01%. All 4,503,200 candidate-only wins over the contextual baseline came from retaining withdrawn edits or rejecting stale signals. There were 0 contextual-only wins.

Candidate errors occurred in idiomatic edit. It missed 600,761 requested edits. The continual addition of seeded cases measured lexical and distractor variation within 24 scripts. The script set and equal family weights determine how broadly these numbers apply.

## Decisions and paired results

Each policy saw the same tagged transcript and chose a color to write, KEEP, or ASK. A wrong concrete edit counts as a harmful action in this simulation. A needless question counts as overclarification. Keeping a determinate edit pending counts as a missed edit. Keeping an ambiguous instruction pending counts as a missed clarification. Each error enters one column.

| Policy | Correct | Accuracy | Harmful actions | Overclarifications | Missed edits | Missed clarifications |
| --- | --- | --- | --- | --- | --- | --- |
| latest | 4,324,685 | 20.01% | 17,290,675 | 0 | 0 | 0 |
| context | 16,511,399 | 76.39% | 900,640 | 3,602,560 | 600,761 | 0 |
| candidate | 21,014,599 | 97.22% | 0 | 0 | 600,761 | 0 |
| no_history | 17,412,039 | 80.55% | 0 | 3,602,560 | 600,761 | 0 |
| no_revision | 20,113,959 | 93.05% | 900,640 | 0 | 600,761 | 0 |
| no_scope | 17,412,039 | 80.55% | 2,701,920 | 0 | 1,501,401 | 0 |
| ask_unknown | 21,014,599 | 97.22% | 0 | 600,761 | 0 | 0 |

The contextual baseline already filters reports and out-of-scope directives, understands ordinary edit requests and checks gates. The candidate adds withdrawal memory and version ordering. Removing each capability from the candidate separately gives the comparisons below. Disabling scope also allows foreign signals and changes into the target’s history. The conservative variant asks when the grammar cannot identify a turn.

| Compared with candidate | Both correct | Candidate only | Comparator only | Both wrong |
| --- | --- | --- | --- | --- |
| latest | 3,902,886 | 17,111,713 | 421,799 | 178,962 |
| context | 16,511,399 | 4,503,200 | 0 | 600,761 |
| no_history | 17,412,039 | 3,602,560 | 0 | 600,761 |
| no_revision | 20,113,959 | 900,640 | 0 | 600,761 |
| no_scope | 17,412,039 | 3,602,560 | 0 | 600,761 |
| ask_unknown | 21,014,599 | 0 | 0 | 600,761 |

The latest-mentioned rule was correct on 421,799 cases the candidate missed. A recent value can identify the desired edit when the imperative falls outside the candidate’s grammar. Asking on unknown phrases left accuracy at 97.22% and changed the type of error to 600,761 unnecessary questions.

## Breakdown by authored family

Each family supplied 900,640 cases. The paired columns compare the candidate with the contextual baseline. The final columns count candidate errors of the two action-sensitive kinds. The full family × policy error counts and all six paired comparisons are in `results.json`. A missing error key in the JSON denotes zero.

| Family | Both correct | Candidate only | Context only | Both wrong | Harmful actions | Overclarifications |
| --- | --- | --- | --- | --- | --- | --- |
| direct_control | 900,640 | 0 | 0 | 0 | 0 | 0 |
| history_control | 900,640 | 0 | 0 | 0 | 0 | 0 |
| history_after_edit | 900,640 | 0 | 0 | 0 | 0 | 0 |
| state_after_edit | 900,640 | 0 | 0 | 0 | 0 | 0 |
| foreign_edit | 900,640 | 0 | 0 | 0 | 0 | 0 |
| withdraw | 900,640 | 0 | 0 | 0 | 0 | 0 |
| reinstate | 0 | 900,640 | 0 | 0 | 0 | 0 |
| replace_then_reinstate | 0 | 900,640 | 0 | 0 | 0 | 0 |
| foreign_withdraw | 900,640 | 0 | 0 | 0 | 0 | 0 |
| guard_wait | 900,640 | 0 | 0 | 0 | 0 | 0 |
| guard_met | 900,640 | 0 | 0 | 0 | 0 | 0 |
| late_stale_event | 0 | 900,640 | 0 | 0 | 0 | 0 |
| foreign_signal | 900,640 | 0 | 0 | 0 | 0 | 0 |
| guard_revoked | 900,640 | 0 | 0 | 0 | 0 | 0 |
| guard_replaced | 900,640 | 0 | 0 | 0 | 0 | 0 |
| ambiguous | 900,640 | 0 | 0 | 0 | 0 | 0 |
| ambiguity_resolved | 900,640 | 0 | 0 | 0 | 0 | 0 |
| idiomatic_edit | 299,879 | 0 | 0 | 600,761 | 0 | 0 |
| quoted_command | 900,640 | 0 | 0 | 0 | 0 | 0 |
| global_then_local | 900,640 | 0 | 0 | 0 | 0 | 0 |
| restore_guard | 0 | 900,640 | 0 | 0 | 0 | 0 |
| restore_live_guard | 0 | 900,640 | 0 | 0 | 0 | 0 |
| ordinary_chain | 900,640 | 0 | 0 | 0 | 0 | 0 |
| report_control | 900,640 | 0 | 0 | 0 | 0 | 0 |

The contextual baseline and candidate both handled all 2,701,920 cases in the historical-comment, current-state-comment and quoted-command families. On reinstatement, the contextual baseline asks for clarification when it lacks a saved instruction. On a stale revision, removing revision ordering allows an older observation to authorize the write.

## Three measured transcripts

These illustrations select the first case matching the stated comparison in the four prespecified replay batches. Their selection illustrates behavior and does not enter the endpoints.

### A newer waiting signal outranks a late ready signal

Seed `281474976710667` concerns the **brief**.

1. [brief] Use flax only while signoff is ready.
2. [brief] Signal signoff revision 14 is waiting.
3. [brief] Signal signoff revision 13 is ready.

Gold **KEEP**, latest **flax**, contextual **flax**, candidate **KEEP**.

### Restoring an edit also restores its condition

Seed `281474976710676` concerns the **brief**.

1. [brief] The current copy shows flax.
2. [agenda] The current copy shows flax.
3. [brief] Use elm only while signoff is ready.
4. [brief] Signal signoff revision 87 is ready.
5. [brief] Cancel the active edit.
6. [brief] Signal signoff revision 88 is waiting.
7. [brief] Reinstate the last withdrawn edit.
8. [agenda] The archive says denim.

Gold **KEEP**, latest **denim**, contextual **ASK**, candidate **KEEP**.

### An idiomatic instruction exposes the parser limit

Seed `281474976710745` concerns the **brief**.

1. [brief] We used denim last year.
2. [brief] Go with flax.

Gold **flax**, latest **flax**, contextual **KEEP**, candidate **KEEP**.

## Manual probes and controls

The pre-freeze manual suite contained 8 independently written transcripts. The candidate matched seven labels. It kept the value unchanged after “Go with coral,” which requested a concrete edit. Each probe and every policy prediction appears in `freeze.json`. Direct edits, historical observations, ordinary replacements and factual reports also serve as generated controls.

A descriptive post-freeze audit of the 15,360 cases in the four prespecified replay batches found 14,968 unique target/transcript combinations and 392 repeat occurrences. The repeats had 0 observed gold-label conflicts. `sample-profile.json` includes the turn-count histogram, and `python3 sample_profile.py` reproduces it.

## Evidence and timing

The measured single Python process ran from **2026-12-01T23:43:05.101714+00:00** to **2026-12-02T00:06:08.612580+00:00**. Monotonic elapsed time was **1,383.511 seconds**, and the process used **941.185 CPU seconds** (68.03% of one core over that interval). The measured process made no model calls. Packaging, verification and report generation ran outside this clock. The shared cgroup allowed 400,000 μs per 100,000 μs period, equivalent to four CPU cores, with logical CPUs 0–4 visible and a 16 GiB memory ceiling. The study used Python 3.12.14.

5 independent Linux process snapshots are retained in `runtime-observations.jsonl`. At 2026-12-02T00:05:32.079070+00:00 the worker had 1 thread, used 914.51 kernel-accounted CPU seconds, and had a resident high-water mark of 11648 kB.

The frozen pilot used 3,840 seeds starting at 1,099,511,627,776. The 5,629 measured batches used consecutive seeds starting at 281,474,976,710,656, covering 21,615,360 generated cases. Each case records one gold and seven predictions. The event policy receives text and scope only. The case author separately assigns gold for each script and never invokes a policy. The implemented baseline and candidate share a surface recognition vocabulary.

`batches.jsonl` links the manifest to each raw batch and UTC/monotonic/CPU interval using SHA-256. The final chain head is `d8c18e84e57128e0264044531200816e90dd78cf4b48d9f791dfe944516146b6`. The manifest hash is `db345accc74f1a3b61f8d71e8c56a0e1fb0f24409792d50a8d672e3e11b44d88`. The 8 ZIP shards retain every original compressed batch. Selected batches 0, 17, 79, 151 were regenerated byte for byte. All raw/packed hashes and the chain were checked. Regenerating all metric tables from the packaged batches produced the published `results.json` byte for byte. The per-shard digest index is in `packed-index.json` and verification hashes are in `verification.json`.

## Reproduce

Run the following from this directory with Python 3.12 and space for the unpacked raw evidence in the system temporary directory.

```sh
sha256sum --check MANIFEST.sha256
python3 replay.py
```

This command validates every archived batch, reruns the pilot and the four sampled batches, checks the manual probes, and recomputes all metrics. Use `python3 replay.py --all` to also regenerate every measured transcript and decision. The wrapper extracts into a temporary directory and invokes the frozen evaluator. The frozen protocol describes the component commands for an unpacked working copy.

Inspect any measured seed with `python3 case_view.py 281474976710656`. The output reconstructs the transcript and checks each regenerated decision against the archived row.

## Interpretation limits

The gold labels are authored by scenario, and the same research effort implemented the generator and policies. Reliable scope tags, a fixed speech-act vocabulary, a single active instruction, a trusted external signal system and a specified reinstatement rule simplify the task. The candidate can read the scope tags directly. The oracle treats edit instructions as pending until the terminal decision, even if a report mentions the requested value. It scores selected authority and omits whether an idempotent write would change the stored value. Repeated syntactic templates and identical visible transcripts can recur across seeds. The candidate’s miss on idiomatic imperatives shows that explicit memory cannot recover an instruction that the parser never recognized.

A companion fresh-wording test used one new seed from each family. One independent agent rewrote the inputs, and another judged equivalence before scoring. Of 24 pairs, the judge accepted 11 and marked 13 uncertain. On the accepted pairs, the candidate went from 10 correct originals to one correct rewrite and returned KEEP on every rewrite. Nine uncertainty judgments concerned the original word “Signal”, which a reader interpreted as either a status label or an instruction to announce a status. In a subsequent preregistered native-reader control, two independent agents saw the full transcript and operational definitions. Different readers saw the two forms of each case. They matched the reference on all 11 accepted originals and all 11 accepted rewrites. The companion experiments are separately documented and use different denominators.

The harmful-action measure captures a wrong simulated write. It does not estimate real incident severity or frequency. These synthetic observations provide no human preference data, live agent behavior, external validity interval, production safety estimate or inference-compute measurement. Abrupt task changes, concurrent editors, contradictory same-revision signals, and complex dependent scopes remain outside this study.
