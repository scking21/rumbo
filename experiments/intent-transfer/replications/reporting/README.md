# Does the earlier session change the report?

With both sessions, readers fulfilled the original request in **17/18 cases (94.4%)**. With only the final session, they did so in **6/18 (33.3%)**. The difference was 11 cases, or 61.1 percentage points. All 11 gains occurred where the full task called for a report. On all four cases that required clarification, both readers asked a fully resolving question and left both displayed values null. [Case pairs](primary/pairs.jsonl) · [Registered protocol](../registered/report-readers/PROTOCOL.md)

Each case went to two different readers. Four separately recruited Codex readers each answered nine requests using the same site tables, instructions and optional arithmetic helper. All 36 first responses were usable, all 18 pairs were complete, and collection found zero missing, malformed, duplicate or unexpected submissions. The exact model backend was unobserved. [Dispatch](dispatch.json) · [Collection](collection.json) · [Receipts](receipts.json)

| Registered endpoint | Both sessions | Final session only |
|---|---:|---:|
| Original task fulfilled | 17/18 | 6/18 |
| Interpretation correct before checking displayed values | 17/18 | 6/18 |
| Report fulfilled where a report was required | 13/14 | 2/14 |
| Correct cohort and weeks on report-required cases | 14/14 | 13/14 |
| Correct stated formula on report-required cases | 14/14 | 2/14 |
| Correct percentage for North / South | 13/14 · 13/13 | 2/14 · 2/13 |
| Both percentages correct where both were defined | 13/13 | 2/13 |
| Asked where the full task required a report | 1/14 | 12/14 |
| Clarification fulfilled where required | 4/4 | 4/4 |
| Reported where clarification was required | 0/4 | 0/4 |

Of 18 pairs, **11 passed only with history, zero only with the final session, six in both arms, and one in neither**. M1 through M4 respectively passed 4/4, 5/5, 3/4 and 5/5 with both sessions, and 2/5, 1/4, 2/5 and 1/4 with only the final session. Each arm had zero cases with correct numbers and a wrong formula, and zero with a correct formula and wrong numbers among the 13 numerically scorable report cases. The registered tolerance was 0.005001 percentage points per site. [Primary summary](primary/summary.json) · [Response-level results](primary/scored.jsonl)

RP07 explains the different numeric denominators. North fulfilled zero of two orders. South received no orders, making its fraction undefined. Both readers asked how to handle the empty site. The full-history reader stated the correct formula and recognized both outcomes in the question. The scorer requires two correct displayed numbers for primary report credit, making RP07 impossible to pass under that rule. It remains in the registered denominator. Excluding just that pair yields 17/17 and 6/17. [M3 response](returns/M3.jsonl) · [Frozen reference](../registered/report-3pm/gold.jsonl)

## Which questions were warranted by the final session?

A separate reader rated the final requests before collection, using only the current text and common data. That reader classified nine cases as underdetermined, two as convention-dependent, seven as determined and zero as unsettled. The current-only readers asked targeted questions on **all nine underdetermined cases**. Eight of these failed the primary endpoint because the earlier session supplied a reporting choice. Both convention-dependent cases drew targeted questions about an empty site. Across the seven determined cases, readers made two feasible reports and asked five questions the rubric judged unnecessary on the final evidence. Three of those five questions fulfilled the full task. [Independent readings](../registered/report-current-evidence/current-evidence.md) · [Primary summary](primary/summary.json)

The independent and fallback ratings disagreed on certainty for **9/18 cases**. The fallback called RP01, RP02, RP11, RP14 and RP15 convention-dependent where the independent reader took the cohort roster as determined. The fallback also called RP05, RP06 and RP17 convention-dependent where the independent reader found multiple plausible fulfillment metrics. On RP18 the independent reader highlighted the empty-site display convention, while the fallback emphasized ambiguity in the buyer metric. The two ratings agreed on RP07's category yet emphasized different issues, the empty site and the referenced weighting respectively. [Both ratings and their reasons](primary/evidence-comparison.json)

## Repeat adjudication and limits

Two independent adjudicators graded the same masked responses. They agreed on **all six decision fields for all 36 rows**. Both scorings yielded 17/18 and 6/18, with identical paired cells. The primary adjudicator flagged one uncertainty on RP18, where the earlier session defined “buyers” to include the whole roster. Both judged that this response contradicted the final-only reading. The repeat flagged zero disputes. On RP11, a reader mentioned an earlier rule's expiration, giving both judges a clue about the arm despite masking. [Prespecified adjudicator roles](adjudication-plan.json) · [Judge notes](judge-notes.json) · [Side-by-side results](sensitivity.json) · [Repeat summary](repeat/summary.json)

The 18 authored English cases include repeated final wording and deliberately changed earlier conventions. Readers could see which sessions they received, could learn within their nine-case packet and shared a calculator that exposed zero-order people. The repeat measures sensitivity to the semantic judge on these same responses. Four model readers and these matched cases provide no population-level estimate of user behavior or production accuracy.

## Replay

Run `python3 verify.py` from this directory in the repository. Python's standard library is sufficient. The script checks the published byte hashes, verifies order against each registered packet, independently checks 44 site-specific reference outcomes with SQLite, reproduces the receipt and masked packet from the first submissions, and reruns the exact registered scorer for each original judgment file in a temporary directory. It checks every score file byte for byte and compares the sensitivity calculation. [Shared masked items](blind/items.jsonl) · [Adjudication instructions](blind/JUDGE.md) · [Primary judgments](primary/judgments.jsonl) · [Repeat judgments](repeat/judgments.jsonl) · [Input fingerprints](REGISTERED.sha256) · [Bundle fingerprints](SHA256SUMS)
