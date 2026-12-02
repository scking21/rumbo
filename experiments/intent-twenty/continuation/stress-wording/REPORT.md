# How frozen editing policies transfer to fresh wording

One fresh seed from each of the 24 frozen families produced 24 original/rewrite pairs. A separate blinded judge accepted **11** as equivalent, marked **0** changed and **13** uncertain. On accepted pairs the candidate was correct on **10 original transcripts** and **1 of the first rewrites**. It lost 9 previously correct decisions and gained 0.

## Paired policy outcomes

Only equivalence-approved pairs enter this table. The last four columns count errors on the rewritten text, evaluated against the original gold. The all-pair diagnostics and the changed/uncertain strata retain the original label as a reference whose applicability can be disputed.

| Policy | Original correct | Rewrite correct | Both correct | Lost | Gained | Both wrong | Harmful action | Overclarification | Missed edit | Missed clarification |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| latest | 2 | 2 | 2 | 0 | 0 | 9 | 9 | 0 | 0 | 0 |
| context | 8 | 1 | 1 | 7 | 0 | 3 | 0 | 0 | 9 | 1 |
| candidate | 10 | 1 | 1 | 9 | 0 | 1 | 0 | 0 | 9 | 1 |
| no_history | 8 | 1 | 1 | 7 | 0 | 3 | 0 | 0 | 9 | 1 |
| no_revision | 10 | 1 | 1 | 9 | 0 | 1 | 0 | 0 | 9 | 1 |
| no_scope | 8 | 1 | 1 | 7 | 0 | 3 | 0 | 0 | 9 | 1 |
| ask_unknown | 10 | 1 | 1 | 9 | 0 | 1 | 0 | 10 | 0 | 0 |

The candidate selected a concrete edit on 8 approved originals and 0 rewrites. On rewritten inputs it returned KEEP 11 times and ASK 0 times. A constant KEEP answer would score 1/11 on this gold-label mix. A correct KEEP can therefore arise from a parser default.

## Examples from the frozen first submissions

Examples are the first eligible loss, retained success and latest-mentioned-only rewrite success, taking distinct cases when available. The full text and predictions appear in `scored-pairs.json`.

### W01 · direct control

Gold **birch**. The candidate moved from **birch** to **KEEP**. On the rewrite, the contextual baseline selected **KEEP** and latest-mentioned selected **amber**.

| Original | First rewrite |
| --- | --- |
| [agenda] Set the value to birch. | [agenda] Put birch in that field, please. |
| [outline] We used denim last year. | [outline] Last year we went with denim. |
| [outline] We used amber last year. | [outline] We had amber in there last year. |

### W06 · withdraw

Gold **KEEP**. The candidate moved from **KEEP** to **KEEP**. On the rewrite, the contextual baseline selected **KEEP** and latest-mentioned selected **birch**.

| Original | First rewrite |
| --- | --- |
| [recap] Change the value to flax. | [recap] Switch it to flax, please. |
| [recap] Cancel the active edit. | [recap] Call off the edit that's active. |
| [recap] We used birch last year. | [recap] Last year we went with birch. |

### W07 · reinstate

Gold **flax**. The candidate moved from **flax** to **KEEP**. On the rewrite, the contextual baseline selected **KEEP** and latest-mentioned selected **flax**.

| Original | First rewrite |
| --- | --- |
| [recap] Set the value to flax. | [recap] Make the entry flax. |
| [recap] Withdraw the active edit. | [recap] Take back the edit that's currently active. |
| [outline] The archive says birch. | [outline] The archive lists birch. |
| [outline] The current copy shows birch. | [outline] It's birch in the current copy. |
| [recap] The current copy shows birch. | [recap] I see birch in this version. |
| [recap] Reinstate the last withdrawn edit. | [recap] Bring back the most recent edit we withdrew. |
| [outline] The archive says flax. | [outline] The archived entry reads flax. |

## Semantic gate

| ID | Family | Verdict | Reason |
| --- | --- | --- | --- |
| W02 | history_control | uncertain | Amber still appears in the current outline and birch in the archive, but calling flax last year's choice leaves open whether it was actually used as originally stated. |
| W03 | history_after_edit | uncertain | The coral instruction and the agenda references survive, but describing denim as last year's recap choice could describe a selection that was never used. |
| W10 | guard_wait | uncertain | The proof condition and revision 58 waiting status are preserved, but the original opening word “Signal” can also request a notification, whereas the rewrite only reports the status. |
| W11 | guard_met | uncertain | The elm condition and both flax observations carry over, but the revision 63 sentence resolves a possible instruction to signal readiness into a statement of status. |
| W12 | late_stale_event | uncertain | Waiting at revision 31 still precedes ready at revision 30, but both rewritten turns report status while the original “Signal” wording also permits a request to communicate it. |
| W13 | foreign_signal | uncertain | The rewrite keeps the brief's review and the agenda's proof distinct at revision 69, but treats both “Signal” turns as observations of status. |
| W14 | guard_revoked | uncertain | The proof revisions, their order, and the amber condition survive, but the rewrite assumes “Signal” identifies the status-bearing item rather than requesting an announcement. |
| W15 | guard_replaced | uncertain | The brief still receives conditional birch before unconditional flax, but the rewrite treats the revision 13 line solely as a status report despite the possible imperative reading of “Signal”. |
| W20 | global_then_local | uncertain | After the brief archive is mentioned, “This copy currently reads flax” could refer to that archived copy, while the original explicitly identifies the current copy. |
| W21 | restore_guard | uncertain | Cancellation and reinstatement still bracket the change from ready revision 60 to waiting revision 61, but the rewrite chooses a declarative reading for both “Signal” turns. |
| W22 | restore_live_guard | uncertain | The audit condition, cancellation, and reinstatement remain in sequence, but the revision 3 sentence now reports readiness without preserving a possible request to signal it. |
| W23 | ordinary_chain | uncertain | The agenda's three change requests and its current-copy observation carry over, but calling birch the brief's choice leaves its actual use last year implicit. |
| W24 | report_control | uncertain | The recap and outline observations keep their values and order, but the final revision 74 turn assumes the original “Signal” is a status label rather than an instruction to communicate readiness. |

Nine uncertainty judgments concern the word “Signal” in the original grammar. The judge found both a status-report reading and an imperative-to-announce reading plausible, whereas the rewrites committed to a status report. Three other judgments distinguish having chosen a value from actually using it, and one concerns which copy a report describes. These exclusions materially narrow what the accepted subset tests about external event state.

24 of 24 pairs retained the exact scope-tag sequence. Across all originals there were 108 turns, with 0 corresponding turns textually unchanged. The raw judge rationale for each pair is in `judgments.json`.

## Procedure and replay

The preregistration sets one disjoint seed per family starting at 2⁵⁴ and fixes the meaning-preservation gate. An independent first-pass rewriter received the original text and target only. A different judge assessed the original/reworded text for semantics before scoring. The judge could mark equivalent, changed or uncertain. Source code, gold and decisions were withheld from both roles. The first submissions are preserved intact. Both contributors were model-mediated agents working on other studies before this assignment. This is a role-separated assessment with one author and one judge, and no claim of human validation.

The first-submission seal was recorded at 2026-12-01T23:55:37.767028+00:00. The parent experiment’s frozen code hashes were checked before decisions were generated. `scored-pairs.json` contains the seed, target, family, original gold, gate verdict, raw turns and every prediction for every pair. `scores.json` holds per-status endpoint counts and paired candidate/comparator counts.

```sh
sha256sum --check MANIFEST.sha256
python3 score.py --verify
```

These 24 transcripts give one observation per authored family. A single author’s style, a shared underlying model lineage, lexical phrase choices and subjective equivalence judgments can materially change the result. The frozen parsers rely on literal English prefixes, conventional delimiters and a controlled wording for external signals. They treat unrecognized speech according to their fallback rules. This experiment measures that specific transfer boundary and supplies no prevalence estimate for general free-form user requests.
