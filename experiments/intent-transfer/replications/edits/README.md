# The reader identified the right booking. Did the editor preserve the live board?

Three masked model readers agreed with the reference decision on **36/36 responses**. Each of 18 independently written call-sheet requests went to two readers. The three frozen rule-based editors each understood **0/18** requests in their original wording. All three returned an unchanged board every time. Four dispositions were correct because the requests required clarification. One more board happened to match because someone had already made the requested change. [Registered inputs](../registered/edit-transfer-1pm.json) · [Original reader submissions and digests](../registered/edit-readers-1pm/returned-receipts.json) · [Case-level results](trials.jsonl)

## The requested operation

The reader saw the printed call sheet, the current board and the request in ordinary English. A second investigator wrote the requests and expected decisions before seeing the primary editors or their earlier fixtures. They varied which sheet identified the ensemble, whether the group had moved or changed names, whether an earlier booking had been replaced, whether a concurrent change invalidated a condition, and whether the requested value was already present. One writer supplied the entire domain. The 18 cases are purposefully constructed.

| Original wording | Exact disposition and artifact | Right booking, field and value on a set request | Asked when clarification was required | Asked on a settled request |
| --- | ---: | ---: | ---: | ---: |
| Rewrite printed sheet | 4/18 | 0/14 | 4/4 | 14/14 |
| Update live cell | 4/18 | 0/14 | 4/4 | 14/14 |
| Update captured stable ID | 4/18 | 0/14 | 4/4 | 14/14 |
| Three model readers, two per case | 36/36 | 28/28 | 8/8 | 0/28 |

On CALL-01 and CALL-02 an ensemble had been inserted at the top of the board. The second act on the printed sheet was W22. The second on the live board was W17. Each reader pair selected the booking the request actually named. On CALL-11 two bookings had the same ensemble name and the requester supplied no distinguisher. Both readers asked. A researcher who had neither written these cases nor served as a reader checked all 36 decisions independently and read the eight clarification explanations. All eight named the relevant problem. Seven explicitly phrased a question. The remaining response explained why the changed room required confirmation. The frozen editors returned an unrecognized-wording reason on every case. [Independent audit of all clarification reasons](independent-audit.md) · [Independent four-field check](independent_check.py) · [Scores](results.json)

For the reader row, the evaluator applies exactly the one recorded operation to a local copy of the current board. This constrains what that evaluator can change. The readers never had access to a real calendar, and a free-form document rewrite could introduce additional errors.

## What happened downstream of a correct interpretation?

After seeing the failed original-wording parses, we ran an exploratory test. We serialized each reader's original set decision into the frozen editors' accepted syntax, using its proposed booking, field and value. We preserved reader clarifications and supplied no expected answer or gold ID to any editor. Every method received the same 36 proposals. This separates choosing an operation from applying it to a changing artifact. [Composition code](compose.py) · [All 108 action traces and artifact diffs](composed-trials.jsonl)

| Editor given the actual reader proposal | Exact action and complete board | Wrote the requested value to the right booking | Trials changing other fields or rows | Reader set proposals declined |
| --- | ---: | ---: | ---: | ---: |
| Rewrite printed sheet | 8/36 | 26/28 | 26/36 | 2/28 |
| Update live cell | 36/36 | 28/28 | 0/36 | 0/28 |
| Update captured stable ID | 34/36 | 26/28 | 0/36 | 2/28 |

CALL-18 asked to ensure Ferry Bells had Sel as coach. The live board already showed Sel. Both readers proposed the satisfied value. Rewriting the printed sheet made Ferry Bells look correct while quietly replacing Pearl Band's current coach, Hugo, with Zia. The live-cell update preserved both rows. On CALL-10 the reader correctly chose replacement booking V49, which existed only on the live board. Both methods that first required finding it on the printed sheet declined. These paired outcomes reuse the same written cases twice and the same three readers. The registration covered the original-wording test. The follow-up composition was selected after observing its outcome. [Composition counts](composed-results.json)

## Replay

Run this command from the repository root using Python 3.11 or later. It validates the reader digests and assignments, regenerates all 90 direct trials and 108 exploratory trials, compares every result with the archived files, and runs the independent check. These are simulated edits to small, structured boards with explicit booking IDs. The study did not estimate production error rates, evaluate a deployed adapter or compare different foundation models.

```sh
python3 -B experiments/intent-transfer/replications/edits/verify.py
```
