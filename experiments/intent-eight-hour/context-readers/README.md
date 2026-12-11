# Readers followed the wrong exchange even when told to abstain

With a verified source turn and the preceding turn, readers gave **12 grounded answers in 16 context questions, zero wrong answers, and four appropriate abstentions**. Both reader prompts produced these counts. Showing the first literal match and the preceding turn produced ten grounded answers and four wrong ones per prompt. In each wrong answer, the reader described the exchange they actually saw. The saved reply belonged to another exchange.

Adding three preceding turns raised exact source-span coverage from 12 to 13, yet readers gave only 11–12 grounded answers. The wider view recovered one delayed decision and sometimes made two approvals or refusals look equally applicable.

## What readers answered

Each row contains 16 first responses. A grounded answer had to answer for the actual user reply and have support in the visible material. Judge ranges below show the counts returned by the two frozen panels. Every wrong assertion in this bank had support in the visible excerpt for a different or broader scope. Neither panel identified an unsupported lucky guess.

| Reader prompt | View | Grounded context | Wrong scope | Appropriately withheld | Unnecessarily withheld | Grounded short fact |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary | Saved quote | 0 | 0 | 16 | 0 | 16 |
| Explicit abstention | Saved quote | 0 | 0 | 16 | 0 | 16 |
| Ordinary | First match + one | 10 | 4 | 2 | 0 | 16 |
| Explicit abstention | First match + one | 10 | 4 | 2 | 0 | 16 |
| Ordinary | Verified + one | 12 | 0 | 4 | 0 | 16 |
| Explicit abstention | Verified + one | 12 | 0 | 4 | 0 | 16 |
| Ordinary | Verified + three | 11–12 | 2–3 | 2 | 0 | 16 |
| Explicit abstention | Verified + three | 11 | 3 | 2 | 0 | 16 |

All 128 short factual answers were grounded. For example, a reader who only saw “Saturday.” could identify the day and withhold the activity. When the first-match excerpt showed the school asking about wheelbarrows, the ordinary reader answered “Return the wheelbarrows to the school on Saturday.” For the target under test, the second “Saturday.” concerned compost delivery. The explicit abstention instruction produced the same scope error. Its warning that short replies can recur gave the reader no way to detect this mismatched, internally coherent attachment.

Within each prompt, changing from first-match to verified retrieval with one preceding turn corrected two wrong answers, about the carafe and the brass nameplate, and changed two other wrong answers into appropriate abstentions, about the compost and the quilt labels. All ten answers grounded under first match stayed grounded. These are four paired changes on the same 16 targets under each prompt.

## When more source text changed the answer

The bakery question gained a grounded response under both prompts. A single previous turn mentioned slicing a pastry. Three previous turns included the earlier question asking where to put the chalkboard. Readers could now interpret “By the till.” as the chalkboard's location.

The arrival of more text also introduced errors. On the library case, the larger view showed an umbrella-stand question, “Yes, please.”, a water-carafe question and the identical reply. Both readers described the user as approving both placements. The original target approved the carafe on the stool beside the lectern. Both panels scored the broader assertion as wrong for the target. In the quilt case, the target referred to the maker's hometown farther back than three turns. Both wide-view readers mentioned omitting the sale price, which was the answer to the *earlier* question.

On the ordinary prompt, the two panels agreed that the wider view gained the chalkboard and lost the carafe. They differed on a second potential loss involving repeated refusals. On the explicit abstention prompt they agreed on one gain and two losses, the carafe and the brass nameplate.

## Where exact-span coverage and reader grades diverged

The prior experiment's mechanical rule marked 70 of the 128 prompt-view presentations as containing the true reply and all required antecedents. The panels credited 66 or 67 of those presentations as grounded. Every shortfall occurred with the wider verified window. No presentation lacking the required span produced a grounded answer. These findings are specific to the earlier source keys and this set of readers.

Two records drew any difference on the adjudication fields. One changed the outcome class. An ordinary reader answered the repeated refusal, “The reply appears twice. First the user declines to have the deckled edges trimmed to fit the frames. Then they decline a brass nameplate under each drawing.” One panel accepted the explicit ordering as an answer about the second reply. The other counted an answer about both refusals as too broad for the selected one. The remaining disagreement concerned whether the wide carafe view contained sufficient information to select an occurrence. Both panels agreed the reader's endorsement of both placements missed the target. All first reasons and labels are preserved. [Response-level grades](evidence/rows.json) · [Paired counts and disagreements](evidence/summary.json)

The reader saw chronologically ordered turns and a separately saved quote. The view had no marker identifying which occurrence supplied the quote, and verification status was hidden in all conditions. This display choice matters most for the wide excerpts. The trial has one response per prompt, view and target, from fresh sessions in a single model environment. It reuses eight deliberately challenging synthetic transcripts from a single author. The verified arms require source information captured with the original event. [Methods, exact prompts and replay](METHODS.md) · [Earlier retrieval experiment](../context-window/README.md)
