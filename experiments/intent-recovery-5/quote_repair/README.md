# Can a handoff preserve the condition that decides permission?

The first quote-first renderer sometimes kept the action and dropped its qualification. The follow-up prototype tries to display the whole relevant quote. If that fails, it asks the reader to open the source item by ID. It also attempts to include the complete sentences it recognizes as decision clauses. Both the repair and a separate test set were frozen before testing them together.

On the 72 development pairs that revealed the problem, the repair retained both decisive phrases in 72/72 at 1,500 characters, up from 66/72. The independent test showed a much narrower benefit. [Design and development results](METHOD.md)

## Independent reversals

A different agent wrote 14 new pairs without seeing the repair. The target quote is about 2,800 characters. Six decisions turn on one clause and eight require combining two. A deliberately confusable row contains the policy wording but applies to a different item. Credit requires that the view display every decisive phrase as source evidence for the correct item on both sides of the pair. The 24-character budget cannot fit the evidence. A concise, attributable answer fits in 450 characters in all 28 cases.

| Character budget | Published view | Two-stage lookup | Quote first | Quote first with repair |
| ---: | ---: | ---: | ---: | ---: |
| 24 | 0/14 | 0/14 | 0/14 | 0/14 |
| 450 | 0/14 | 3/14 | 5/14 | 0/14 |
| 900 | 0/14 | 6/14 | 9/14 | 1/14 |
| 1,500 | 0/14 | 6/14 | 9/14 | 11/14 |
| 12,000 | 14/14 | 6/14 | 14/14 | 14/14 |

At 1,500 characters the repair gained three pairs and lost one relative to quote first. It directed the reader to open the target's full quote on all 28 sides, including the five sides where it still omitted decisive evidence. At 450 characters it produced identical results for six pairs with opposite decisions. The repair can make a missing decision explicit while also displacing evidence a reader could have used. These tests measure the view. No agent followed the lookup or took the proposed action.

The independent scorer could parse the full quotes but did not recognize either renderer's labeled multi-excerpt syntax. Its frozen scores for both quote-first variants are therefore zero at the three intermediate budgets. The table uses a second pass that recognizes those two syntaxes and applies the original item-ID, source-fragment, clause and budget checks. The display text and lengths are identical in both passes. Both scores and each displayed view are available below. Exact source wording is a deliberately stringent endpoint. A faithful paraphrase or a correct answer guessed without the source receives no credit.

As a regression check, the repair produced exactly the original quote-first view on all 20 primary record questions and on 9 of the 15 hard questions. The six changed hard views did not receive a new blinded reading. The reader results for the original quote-first method apply to the original views.

Run `python evaluate.py` from this directory to regenerate the 560 views and both scores. To inspect a local record, run `python try_view.py /path/to/record.json --arm quote_repair --question "What did the user authorize?"` from the parent directory. [Frozen holdout](holdout.py) · [Freeze manifest](holdout-freeze.json) · [Results](holdout-results.json) · [Exact views with per-side scores, gzipped JSONL](holdout-views.jsonl.gz)
