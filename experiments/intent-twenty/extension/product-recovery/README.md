# Recovering a current instruction from a Rumbo record

The revised lookup recovered the right action, current evidence and history on **20 of 24 independently authored cases**, up from **17 of 24** for the first revision. All three gains were decisions that needed review. Both revisions recovered six of the nine decisions the user had settled. A persistent reader using the existing lookup commands and the revised evidence policy got the same 20 cases right. The revised command saved 83 helper invocations across those 24 cases on each integration. [Second trial](followup/evidence/summary.json) · [Independent score audit](followup/evidence/independent-audit.json)

One direct report still accepted a weekday when the user asked for the time of day. Removing supplied scope labels introduced two further unsupported direct reports. [Failure analysis](followup/evidence/independent-audit.json) · [Scope and subject sensitivity](followup/sensitivity/REPORT.md)

The candidate adds `--focus`, `--scope`, and `--source-turns` to ordinary local `lookup --question`. A reader supplies a remembered subject and optionally its project scope, alongside a role-labeled source export. The result separates current quoted wording from the IDs of superseded items and gives physical source line numbers where complete user turns matched. It can report a single settled item, return competing or incomplete evidence for review, or say no current item matched. [Try the prototype or reproduce the evaluations](REPLAY.md) · [Revised patch](followup/candidate.patch)

## What changed across the two trials

The first writer produced 28 synthetic records without access to the candidate. The first revision and scorer were frozen before those records were opened. Its known failures informed a second revision. A different writer, also working without either implementation or the first writer's examples, produced 24 new cases. The second revision was frozen before that set was opened. Each case ran through the Claude-side source CLI and a locally built Codex package. Those surfaces returned identical packets and count as one case. These runs exercised the helpers without launching either host application. [Registration and source hashes](provenance.json) · [First protocol](PROTOCOL.md) · [Second protocol](followup/PROTOCOL.md)

| First unseen set, 28 cases | Exact current IDs | All gold requirements | Unsupported direct reports | Helper calls per surface |
| --- | ---: | ---: | ---: | ---: |
| Default stock display | 21 | n/a | n/a | 28 |
| Stock one-query reader | 23 | 21 | 2 | 85 |
| Persistent stock reader | 23 | 21 | 2 | 141 |
| First revision | 23 | 22 | 2 | 28 |

The first revision found the exact evidence set on seven cases the default display missed and lost five sets the default display had found. Its single joint gain over persistent stock was a question about a completed-only assignment. Searching the complete record let it distinguish archived evidence from an uncaptured user turn. The first trial had ten settled, fourteen review and four no-match cases. [First trial and paired disagreements](evidence/independent-audit.json) · [Raw first-run CLI returns](evidence/events.jsonl)

The default stock command returns candidates. The stock assisted controls open exact items and apply the same source, scope and decision rules as their paired candidate. The persistent stock reader also queries the focused phrase and an explicit former-name question, increases the budget on omission and follows replacement edges. A direct-reading client with full record access can perform a similar scan. The first patch's main practical contribution was putting a scoped evidence check into the ordinary lookup command. [Stock reader implementation](replay.py)

| Second unseen set, 24 cases | Exact current IDs | All gold requirements | Unsupported direct reports | Helper calls per surface |
| --- | ---: | ---: | ---: | ---: |
| Default stock display | 20 | n/a | n/a | 24 |
| First revision | 19 | 17 | 1 | 24 |
| Persistent stock with first policy | 19 | 17 | 1 | 107 |
| Revised lookup | 22 | 20 | 1 | 24 |
| Persistent stock with revised policy | 22 | 20 | 1 | 107 |

The second revision walks back from a matched item to its ancestors, then checks every surviving branch. When no exact subject matches, it can return a partial lexical match for review. It also checks later user turns for explicit corrections. On the original 28 cases it improved to 26 after the design change. That result measures repairs on known cases. The 24-case second trial is the independent replication. [Revised packets and case scores](followup/evidence/observations.json)

In one first-trial case, an agent recorded two replacements for the same poetry-box instruction. One said “Use a handwritten contents card in every poetry box.” The other said “The poetry boxes should have no contents card.” The revised lookup showed both current quotes and their common predecessor. In the second trial it surfaced a withdrawn rehearsal date, a label decision with weak source context and a reopened envelope-seal choice. No formerly correct second-trial answer regressed. [First case](holdout/cases.json) · [Paired second-trial decisions](followup/evidence/independent-audit.json)

## Where direct reporting still fails

The revised lookup directly reported “The hat fitting is booked for Friday at the upstairs mirror” when the user asked for the time of day. Its simple time check treated a weekday as sufficient. It also asked for review when the user had explicitly stated the preference they were asking about and missed two decisions whose paraphrased subjects shared too few words with the record. [All four failures and their gold answers](followup/evidence/independent-audit.json)

A separate audit held the full natural question fixed and changed one caller-supplied input at a time. Shortening eight eligible focus phrases reduced the overall score to 19/24 and introduced one unsupported direct report. Omitting 23 supplied scopes reduced it to 17/24 and introduced two. One question still named Larch club, yet the helper reported Alder club's instruction once the explicit scope field was removed. Relabeling the supporting user turns as assistant turns stopped all six originally direct reports in the nine eligible settled cases. [Sensitivity audit and replay](followup/sensitivity/REPORT.md)

One of the three new correct reviews illustrates this dependence on phrasing. The recorded label choice referred to “that label,” and its predecessor had no human source. The helper requested review because the longer subject only partially matched. Removing the word “artwork” made it report the same item. It had never verified the missing predecessor's source. Source-line equality checks the caller-supplied export. Agent-written scopes, statuses, lineage and the export's authenticity still require judgment. [Paired evidence](followup/sensitivity/evidence/pairs.json)

## Measured cost and normal-entry checks

On the second set, median setup plus lookup took **2.49 seconds** for the revised source helper and **4.50 seconds** for persistent stock. On the packaged Codex helper the medians were **2.52** and **4.28 seconds**. The corresponding lookup-only times were 0.49 and 2.11 seconds on the source helper, 0.52 and 2.35 seconds on Codex. Each direct revised query emitted an average of 354 UTF-8 CLI bytes. The unchanged single stock display averaged 238. The persistent stock reader emitted 1,198 per case across its calls. All timings came from a single shared host during the concurrent research campaign. The median common project setup was 2.02 seconds per case. The medians of the separate stages need not add to the median end-to-end time. [Raw subprocess receipts](followup/evidence/events.jsonl) · [Timings and package fingerprints](followup/evidence/summary.json)

Setup included creating the record with the normal `init`, writing the synthetic state and source export, then running `validate`, `show` and `handoff`. Exporting pinned main, applying the two patches to separate source copies and building all three local packages took 5.41 seconds once. The author supplied focus phrases, scope labels and source turns. Human time to choose those labels, recover a source export, or interpret an ambiguous answer was unmeasured. The primary records have no tracked outcomes, so the outcome handoffs correctly returned `UNTRACKED`. [Setup records](followup/evidence/setup.json)

Both patches passed all 30 upstream checks selected for lookup, Codex packaging and handoff receipts. The revised helper also passed all 16 development scenarios on both surfaces. A separate tracked-project probe kept one verified, one blocked and one runnable outcome through a conflicting lookup. After the verified artifact changed, the ordinary handoff detected stale evidence and made that outcome runnable. [First regression checks](regressions.json) · [Second regression checks](followup/upstream.json) · [Tracked handoff](tracked_handoff.json)

The primary comparisons used unchanged records. A deliberate two-read check changed an item's quote after bounded lookup emitted its ID pointer. Opening the same ID then returned the new quote, while the earlier source-line match referred to the old quote. Running focused lookup again flagged the new wording as unverified. A bare item ID does not bind a later read to the earlier record version. [Changed-pointer receipts](followup/pointer_change.json)

The complete deliverable can be verified offline with `python3 -B verify_bundle.py`. The command checks every listed file, reruns both independent scorers from the raw returns and checks the perturbation packets. [Replay commands](REPLAY.md) · [Manifest](MANIFEST.sha256)

The measured benefit is one-call access to a scoped evidence packet. The remaining semantic and scope failures matter if a downstream agent treats `report` as permission to act. These results cover two purposively constructed synthetic sets and a local deterministic reader. They provide no estimate of general agent task-completion rates or provider token costs.
