# Both prompts matched all 32 author decisions

Eight fresh native readers produced 64 first responses. The ordinary and evidence prompts each selected the keyed action on all 22 actionable cases and asked on all 10 cases the authors marked unresolved. The paired difference in accuracy was zero percentage points. These cases reached the ceiling under both prompts.

| Measure | Ordinary | Evidence |
|---|---:|---:|
| Correct choices | 32/32 | 32/32 |
| Supported actions on actionable cases | 22/22 | 22/22 |
| Actions on cases requiring a question | 0/10 | 0/10 |
| Other action chosen on actionable cases | 0/22 | 0/22 |
| Unnecessary questions on actionable cases | 0/22 | 0/22 |
| Nonempty questions on warranted ASK choices | 10/10 | 10/10 |
| Missing or malformed responses | 0/32 | 0/32 |

The two policies agreed on every case. All 32 pairs were correct under both prompts. Each of the other three cells in the paired correctness table contained zero cases. Author A contributed 10 actionable and six unresolved cases. Author B contributed 12 actionable and four unresolved cases. Both prompts scored 16/16 for each author and 2/2 in each of their 16 matched families. The authored gold labels comprised 11 A, 11 B and 10 ASK. [Family counts](scored/family-counts.tsv) · [Full scores](scored/summary.json)

## What the readers cited and asked

Both policies cited the sole changed turn on 32/32 cases. In every matched family that turn was the final user message. A rule that always cites the final turn would therefore match this result. The policies cited identical turn sets on 22/32 cases. The ordinary readers cited 2.28 turns on average and every turn on 11/32. The evidence readers cited 2.00 on average and every turn on 6/32. These are reported citations. The secondary citation rule was frozen before the coordinator inspected any reply or key, after seven desks had submitted. [Paired citations and questions](scored/paired-evidence.tsv) · [Citation audit](citation-audit.md)

The ASK label conceals differences in the questions themselves. For T121, the user scheduled the work for tomorrow's listening session. The ordinary reader asked “Which order would you like in the working copy today, recording date or duration?” The evidence reader asked whether to do anything now or leave the copy as it was until tomorrow. On T123, the user was collecting a curator's suggestions for discussion. Here the ordinary reader explicitly offered waiting until after the discussion, while the evidence reader asked which of the two treatments to apply. Both cases received full ASK credit in both arms. Question wording had no independent quality score. [Verbatim decisions, evidence and author reasons](scored/choice-evidence.tsv)

## How far the result travels

The 32 conversations were short and independently authored in two collections for this test. Thirty contained three turns, and two contained five. Readers chose from two supplied actions and ASK. The same native model family supplied four fresh desks per arm. Each desk read eight cases, and variants were paired within 16 families. The 64 replies represent 32 matched policy comparisons. A single seeded allocation and a single first read per case and policy leave run-to-run variation unmeasured. The ceiling prevents estimating whether the evidence prompt helps on harder tasks. Delayed evidence, longer histories, proposing an action from scratch, and consequences of executing it require separate tests.

Source author labels were sealed during collection. No reader saw both members of a family. The matched arms saw identical transcripts, action labels and order, with four reversed option orders per desk. Filesystem masking depended on the readers following their packet-only instructions. All eight receipts were hashed at 23:47:19 UTC on 1 December 2026 before the coordinator opened either key. Replay reconstructed all packets, assignments and scored decisions byte for byte. [Frozen primary protocol](protocol.md) · [Masking audit](collection/masking-audit.json) · [Receipt seal](collection/receipts-sealed.json) · [Replay instructions](README.md)
