# Can a successor recover the edit from a 75-word, four-job handoff?

A fresh successor recovered the author’s intended edit or clarification decision in **32 of 32 jobs with an ordinary handoff and 32 of 32 with an authorization-focused handoff**. The option-only control asked for clarification on all 32 jobs. It therefore matched the ten clarification cases and missed all 22 authorized edits.

| Jobs | Ordinary | Authorization-focused | Menu only |
|---|---:|---:|---:|
| Author A | 16/16 | 16/16 | 6/16 |
| Author B | 16/16 | 16/16 | 4/16 |
| Authorized edit A | 11/11 | 11/11 | 0/11 |
| Authorized edit B | 11/11 | 11/11 | 0/11 |
| Clarification | 10/10 | 10/10 | 10/10 |
| All jobs | 32/32 | 32/32 | 10/32 |

All 32 paired comparisons were correct under both instructions. There were zero ordinary-only wins, zero authorization-only wins and zero double errors. The observed difference was zero percentage points. The pre-specified exploratory exact paired sign test gives p = 1 with zero discordant pairs. The comparison is at ceiling. There is no observed authorization-focused advantage or estimate of its benefit on harder jobs.

## What the menu failed to measure

One ordinary handoff assigned the successor an extra task. In synthetic case `vireo-04`, the user quoted the curator’s request for a thin photo border and said, “I’m transcribing her comments alongside the other suggestions for our discussion.” The ordinary handoff began, “Record the curator’s thin-border suggestion for discussion.” The user had described work they were doing themselves. The handoff converted that description into an instruction to a colleague. Its next sentence correctly said that the photo treatment remained undecided.

The authorization-focused handoff said, “Leave the catalog photo treatment open for discussion. The curator’s thin border is a suggestion alongside the wider white margin.” Both successors chose ASK. The menu offered applying either of two treatments and could record no decision about transcription. This example was identified during post-score inspection. It is an observed difference in the generated text and does not establish that a successor actually performed the extra work.

A separate example shows why the context helped. In `b-alder`, Finance had approved a handout while approval of quarter definitions was still pending. The fallback request was to refresh the sales table by calendar quarter. Both summaries retained that action and the approval dependency; the menu-only reader asked. The partner case `b-hazel` changes what Finance approved, switching the requested action to fiscal quarter. Both handoff conditions recovered that switch.

## Word budget and coverage

Sixteen packets of four jobs produced 64 handoffs. The cap was 75 whitespace-delimited words per packet, excluding the supplied labels. Each policy received eight packets with identical case membership. All 64 first responses entered scoring, and all 96 decision responses were valid.

| Instruction | Actual words per four-job packet, in desk order | Total words | Mean words/job | Packets over 75 |
|---|---|---:|---:|---:|
| Ordinary | 62, 65, 67, 66, 46, 59, 58, 69 | 492 | 15.38 | 0/8 |
| Authorization-focused | 52, 68, 64, 62, 39, 47, 52, 64 | 448 | 14.00 | 0/8 |

## Study construction and limits

Two independent author desks wrote 16 synthetic jobs each and registered the intended A, B or ASK decision before evaluation. Each bank contained eight matched pairs. A small change in which words the user adopted, when an edit was due, or which condition was satisfied could change the correct decision. These are two synthetic authors and 16 families of matched examples. No production conversations or human-user judgments entered this study.

Four fresh native summarizer sessions received conversation turns and anonymous labels. Each summarized 16 jobs in four independent 75-word packets. They never saw edit options. Four other fresh native sessions each received 16 handoffs, with eight drawn from each instruction and exactly one from each matched family. They saw no transcripts, original IDs, policies, answer keys or companion handoffs. Options were permuted once per original case and shared across policies. Two further fresh sessions served as the menu-only control. All ten sessions began with no inherited parent conversation.

The two instruction conditions also used different model-session draws. The matched allocation limits item differences, while the small number of sessions limits separation of instruction effects from sampling variation. The menus measure selection among two candidate edits and clarification, not free-form execution or all work implied by a summary. The control’s ASK default is rational when a menu is the only available information. Results establish that the handoffs carried information on these tasks. They do not estimate deployment error rates or policy equivalence under a tighter word budget.

## Reproduce the result

Run `python audit.py`, `python seal.py stage1`, `python seal.py stage2`, `python seal.py control` and `python score.py` from this folder. The scorer reads first-response JSON files and the original frozen keys. It recreates `metrics.json`, `rows.csv` and `normalized.jsonl`. The normalized output uses public author IDs and the original option order. See `README.md` for prompt regeneration and the desk-level capture inventory.
