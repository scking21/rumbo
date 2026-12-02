# How well did the decisions survive independently written requests?

Across 45 inputs that separate reviewers judged equivalent in meaning, the six candidate policies matched the reference on **42 original requests and 15 rewrites**. Twenty-eight previously correct decisions were lost and one previously incorrect decision was recovered. The baselines went from 34 to 13. In an exploratory follow-up, six masked model readers returned the reference result on 45/45 rewrites. Each reader received output-format demonstrations and eight requests from one lane. [Frozen selection and implementation hashes](design.json) · [Paired predictions](predictions.jsonl) · [Native reader outcomes](native-trials.jsonl)

| Task | Equivalent rewrites | Baseline before → after | Candidate before → after | Native reader on rewrite |
| --- | ---: | ---: | ---: | ---: |
| File-size units | 7 | 5 → 2 | 7 → 6 | 7 |
| Top-k selection | 8 | 7 → 0 | 8 → 0 | 8 |
| Assigning named items | 8 | 5 → 4 | 7 → 2 | 8 |
| Ledger rounding | 8 | 6 → 4 | 8 → 4 | 8 |
| Conditional permission | 8 | 7 → 1 | 7 → 1 | 8 |
| Version choice | 6 | 4 → 2 | 5 → 2 | 6 |

For token `99f5403ea470`, “choose as many as 2 proposals by highest impact” became “take the mobility entries with the biggest impact scores, stopping once you've picked two.” The digit-only expression in both frozen readers raised an exception. Both readers threw an exception on all eight top-k rewrites. The exception and message count as an incorrect outcome and remain in the predictions. For `6cf497e0c990`, a rule declaring the courtyard route off limits whenever either location was open led the candidate to report an open decision. On `4faf6e810e45`, three explicitly assigned responsibilities were rephrased and reordered. The candidate asked about distribution even though the pairing was still specified.

## Who saw what

The six tasks were selected to cover different language-facing operations with callable frozen predictors. Within each lane, the fixed seed stream favored distinct case families. Six nonauthor agents each received eight public inputs, then rewrote a single text field for their lane. They could see the structured data. They had no access to target code or gold for this assignment. Three separate reviewers compared originals with rewrites before scoring. They rated 45 equivalent, three uncertain and zero changed. The three uncertain cases remain separate. One used a pronoun that could change the scope of a size limit. Two concerned downgrade permission or the ranking of stable releases. On this uncertain group, the candidate matched the old reference on 3/3 originals and 2/3 rewrites. [First review](review-a.jsonl) · [Second review](review-b.jsonl) · [Third review](review-c.jsonl)

After seeing the fixed policies' transfer losses, the coordinator recruited a different reader for each lane. Each reader saw the rewritten inputs and format demonstrations from other development seeds. They could use local arithmetic on the provided values. Each was excluded from the design, rewriting and equivalence review of their assigned lane. Every first submission is included. The six readers had a different interface, general language capability and costs from the fixed policies. A single reader per domain, model-authored wording, a small constructed sample and the lack of a measured production runtime constrain the comparison. These counts contribute zero seconds to the three-hour stress test. [Reader packets](reader-packets/) · [Original reader submissions](reader-returns/) · [Machine scores](native-summary.json)

| Lane | Independent writer | Equivalence reviewer | Native reader |
| --- | --- | --- | --- |
| 01_units | tw14_allocation | tw20_changes | tw15_csv |
| 02_topk | tw15_csv | tw20_changes | tw16_asof |
| 04_alignment | tw16_asof | tw18_versions | tw17_tradeoff |
| 08_rounding | tw17_tradeoff | tw18_versions | tw20_changes |
| 13_conditions | tw18_versions | tw16_asof | tw19_facets |
| 18_versions | tw19_facets | tw16_asof | tw14_allocation |

From the repository root, run these two commands. The first reconstructs the original cases and repeats the frozen policy calls. The second validates the six native submission digests and rescores those saved responses.

```sh
PYTHONHASHSEED=0 python3 -B experiments/intent-twenty/transfer/score.py
python3 -B experiments/intent-twenty/transfer/native.py
```
