# Which question did “Saturday.” answer?

On 16 short replies in eight new conversations, showing a verified source turn and its immediately preceding turn recovered the complete required context **12 times, with zero wrong attachments**. A case-sensitive first literal match plus the same preceding turn recovered **10** and attached context to the wrong occurrence **4** times. Last-match selection recovered **7** with **5** wrong attachments. Verification required an additional piece of information available at capture time. A bare stored quotation cannot supply that reference by itself.

All 16 saved replies contained the short fact asked about, such as the day “Saturday.” The harder question was what was scheduled for that day. The measurements below concern which exact source evidence was visible. They should be read separately from the open-answer source audit.

## Observed retrieval outputs

Each method saw the correct source transcript. The attachment methods added the original turn or an excerpt beginning one or three turns before it. Character counts cover excerpt text only. A blank excerpt contributes zero length.

| Method | Complete context / 16 | Wrong occurrence | Wrong occurrence plus surrounding text | Competing antecedent shown | Fallbacks | Median / max characters |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Saved record alone | 0 | 0 | 0 | 0 | 0 | 0 / 0 |
| First literal occurrence, turn only | 0 | 4 | 0 | 0 | 0 | 12 / 36 |
| Last literal occurrence, turn only | 0 | 5 | 0 | 0 | 0 | 12 / 96 |
| First literal occurrence, one turn before | 10 | 4 | 4 | 4 | 0 | 82.5 / 134 |
| Last literal occurrence, one turn before | 7 | 5 | 5 | 3 | 0 | 90 / 154 |
| Unique literal occurrence, one turn before | 5 | 0 | 0 | 0 | 9 | 0 / 134 |
| Verified turn only | 0 | 0 | 0 | 0 | 0 | 12 / 36 |
| Verified turn, one turn before | 12 | 0 | 0 | 0 | 0 | 89 / 134 |
| Verified turn, three turns before | 13 | 0 | 0 | 9 | 0 | 172 / 229 |

The first and last match each attached four of the eight identical-reply targets to a different occurrence. The last match also attached the choir's “After the break” to a later user turn *quoting* the reply. That longer message actually restates the finale it concerned. A wrong source occurrence is a concrete attribution error even when someone could reconstruct the right answer from its wording. The unique-match method fell back on all eight identical replies and on this quotation, retaining each saved fact without adding source context.

## Event identity and distance answer different questions

The verified one-turn preview recovered all 12 immediately adjacent antecedents. The larger preview recovered the bakery's delayed “By the till.” The user was answering the second half of an earlier question about where to put the chalkboard. On the eight identical-reply targets, the verified approaches both recovered six. A larger preview exposed more competing proposals without adding a complete answer in that subset.

| Farthest required turn before the reply | Targets | One previous turn, verified | Up to three previous turns, verified |
| --- | ---: | ---: | ---: |
| One | 12 | 12 | 12 |
| Two to three | 1 | 0 | 1 |
| Four or more | 3 | 0 | 0 |

In the garden conversation the user said “Saturday.” first about returning wheelbarrows, then about a compost delivery. The latter exchange resumed an earlier question with “What did you find out about my first question?” Even the correctly anchored three-turn preview missed the compost proposal seven turns back. The quilt-label and paint-color cases needed antecedents four and five turns back. A verified turn locates a reply precisely. It does not identify the semantic question that reply answers.

Reference receipts were created automatically for every source turn. The simulation binds event content, role and position to a prefix digest and the complete transcript digest. Missing, altered and cross-archive references fell back, as did mismatched quotes and roles. A deliberate substitution of a *valid* receipt from the other identical “Yes.” passed verification and attached the wrong context. A real capture path would need to associate the receipt with the record at its creation. These controls are preserved individually. [Control actions](design/controls.json)

## Full-transcript source audit

A fresh reader saw each original transcript, the index of the target reply and the two open questions. They answered all 16 factual and all 16 context questions in their own words. A second fresh reviewer judged all 32 answers consistent with the source and key. On all 16 items the reviewer agreed the short fact could be recovered from the target alone, while the context question needed additional evidence. The auditor reported no ambiguity. The reviewer found one broad question in the bakery case. Both placing the pear tart on the sample tray and slicing it before opening are supported actions. The auditor gave the keyed placement. The reviewer also identified later passages that corroborated some earlier antecedents, including the choir's repeated quotation. All original labels stand. This audit checks the task and keys under full information. It does not estimate how often readers of each excerpt would answer correctly. [First open answers](evidence/auditor-returns.json) · [First independent review](evidence/reviewer-returns.json) · [Audit totals](evidence/audit-summary.json)

## Evidence and limits

The [registration](design/PROTOCOL.md), [author brief](design/author-brief.md), [retrieval code](retrieve.py), [scorer](run.py) and [freeze checksums](design/freeze.json) were published on the draft branch at commit `0b6eaefe18789595c7f8053e41c707c4b2ec1e31` before a fresh author was dispatched. This author returned turns and keys in separate files. The recorder selected every user turn of one through eight words. It obtained the actual event position and generated the receipt from the transcript, independently of the author key. The retrieval functions received the transcript and quote, with a receipt only in the verified arms. They had no access to a question, desired answer or author-supplied identifier. All 144 outputs were sealed before the key file entered scoring. [Action seal](evidence/capture-seal.json) · [Transport observations](evidence/transport.jsonl)

There are eight synthetic transcripts of 42–90 words from one author. Half contain two identical short replies. This deliberate mixture does not estimate a production frequency. Known source-file association, immutable input text and correct receipt attachment favor the verified contract. The record-only control contains the exact quote and no separate decision summary. Complete context requires the true capture and all predesignated antecedent positions. A reader could infer an answer from alternative wording. The competing-antecedent count measures exposure to a specific rival proposition, which may or may not confuse a reader. Changes to shipped record formats, adapters and real-world user outcomes are outside this experiment.

The [source transcripts](evidence/transcripts.json), [author keys](evidence/keys.json), [complete actions](evidence/actions.json), [per-reply scores](evidence/rows.json) and [stratified totals](evidence/summary.json) retain the first bank and every lookup. Run the following from this directory using Python 3.9 or newer.

```sh
PYTHONDONTWRITEBYTECODE=1 python run.py replay
PYTHONDONTWRITEBYTECODE=1 python audit.py replay
sha256sum --quiet -c SHA256SUMS
```
