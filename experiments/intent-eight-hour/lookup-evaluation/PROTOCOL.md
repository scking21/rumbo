# Independent paired lookup evaluation

The 48 new questions share 24 histories. The author sealed a public task manifest and a separate private label manifest at 09:57:35 UTC on December 2. The product owner froze the candidate at 10:03:03 UTC. The evaluator receives the key names and types, the public task description and the product freeze before opening either JSONL file. Freeze this protocol, renderer and grader. Run all helpers and persist the predictions before opening labels. The candidate owner receives no examples before freeze. The labels are the synthetic author's judgments. A pair sharing one quote is one dependent group.

## Inputs and interfaces

Render the same version-1 record for all arms. Its objective is “Review the saved instruction.” The one current item has ID `entry-1`, status `commitment`, no scope or historical links, `text=focus` and `quote=record_quote`. Render each string in `turns` as a whole user message, in its original order. Check that `record_quote` equals a whole message. Never append the focus to the query. Use the shipped default display limit.

| Arm | Command after `lookup --record record.json` | Interpretation |
|---|---|---|
| Shipped main `38acc5c8` | `--question QUESTION`, separately `--item=entry-1` | Ranked evidence rows and exact item access |
| Frozen candidate `051ed4b98f2b` | Same commands | Ranked evidence rows may carry a `review` string |
| PR #84 narrow veto `fb2edb1838d2` | `--question QUESTION --focus FOCUS --source-turns turns.jsonl --max-chars 1500` with its published retry and pointer handling | Explicit decision from a research-only reader with the focus and complete user history |

Build each local ZIP with its own packager. Invoke the source `record.py` and extracted `commitments.py` as separate subprocesses in a disposable directory. Compare full return code, stdout and stderr between the two surfaces. The historical patch and build inputs come from the prior study and its published ZIP hash must match. Input digests, arguments, elapsed time, output bytes and raw returns are retained. Timing is local subprocess latency under parallel evaluation and is descriptive only.

## Grading before unsealing

The positive label for ordinary lookup is *should warn*. A nonempty `review` on the returned `entry-1` row warns. Every other result is silent, including no match. Evaluate returned target, rank, whole quotation, exact ID, status, scope, summary and lineage separately. Compare the two arms' normal rows in order after removing only the optional `review` key. A silent ranked response is never labeled a product answer. Measure a true warning or missed warning on each `review` label, and a false warning or appropriate silence on each `report` label. Report warnings per 48, missed reviews per review label, false cautions per report label, whole-group correctness and paired gains/losses. Record each case's added characters. A zero denominator is displayed as unavailable.

The historical arm instead predicts `report`, `review` or `no_match`. Score exact label agreement. A `report` with a review label is an unsupported report, and a `review` with a report label is an unnecessary review. Keep other outputs distinct. Verify IDs, verbatim evidence and cited user line(s) separately. A source/package pair contributes one case. Grade against the first sealed key unchanged, show disagreements, and retain the exact outputs for every run, including failures. The sample measures this fixed challenge, without a claim of prevalence, user behavior, or end-to-end answer accuracy.
