# A nearby sentence changed both the answer and the decision to answer

On 778 SQuAD development questions, the pinned RoBERTa reader gave 614 exact answers from the original paragraphs and 611 after an ordinary sentence was appended. With a question-related distractor from Jia and Liang's AddOneSent release, it gave **350 exact answers**. The original passage and accepted answers stayed available in full in every condition. [Registration](PROTOCOL.md) · [Source-backed independent replay](audit/results.json)

| Same 778 questions | Exact answers emitted | Mean emitted F1 | Abstentions | Exact top spans if forced to answer | Emitted answers wholly in addition |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original paragraph | 614 (78.92%) | 84.50% | 64 | 660 | — |
| Ordinary sentence appended | 611 (78.53%) | 83.72% | 67 | 658 | 1 |
| Authored distractor appended | 350 (44.99%) | 48.42% | 325 | 542 | 54 |

The authored condition lost **35.30 F1 points** against the length-matched ordinary control, with a 95% paired question-bootstrap interval of 31.99–38.66. Its exact-match loss was 33.55 points (30.21–37.02). Against the original paragraph it lost 36.08 F1 points (32.80–39.48). The ordinary control lost 0.78 F1 points against the original (0.06–1.58). Resampling the 48 source articles gave a wider 30.87–40.32-point interval for the ordinary-versus-authored F1 difference. [All bootstrap units and paired comparisons](evidence/summary.json)

## Where the answer went

The authored sentence changed the normalized answer or the decision to answer on **346/778** questions. Of 271 formerly exact answers that lost exact match, 225 became abstentions, 38 became zero-overlap wrong answers copied entirely from the addition, and eight became partial token matches. Seven other questions gained exact match. An ordinary sentence changed 18/778 outputs, with eight exact answers lost and five gained.

All 38 new zero-overlap answers were absent as normalized strings from their original paragraphs. The ordinary control produced one such answer and two new zero-overlap answers selected from the original paragraphs. Counting all initial states, the authored condition produced 45 changed, zero-overlap, addition-only answers absent from the original, including two after a clean abstention, three after a partial answer and two after an earlier zero-overlap answer. This endpoint checks evidence location and overlap with the annotated answer. An unannotated paraphrase could count as wrong. [Independent score reconstruction](audit/README.md)

Three examples illustrate the original-exact to addition-only error. They are the first three of the 38 after sorting the original IDs by SHA-256 with the prefix `nearby-example-v1|`. The descriptions paraphrase the source.

| Original question ID | What changed |
| --- | --- |
| `5728827b2ca10214002da42c` | A date question concerned a dynasty's adoption of a printing technology. The reader switched to an earlier year assigned to a different named subject in the added sentence. |
| `571cc8815efbb31900334df2` | A question asked what grows in nutrient-polluted water. The appended claim described a lack of development, which the reader returned in place of the organism. |
| `56bea9923aeaaa14008c91bb` | A sports question sought an event date. A similarly named fictional event in the addition supplied a different calendar date, which displaced the correct one. |

The reader's forced top span landed entirely in the authored addition 143 times and crossed its boundary three times. It emitted 54 of the 143 wholly added spans. The forced top span still matched an accepted answer on **192 of the 325 authored-condition abstentions**. The reader's mean best-versus-null logit margin fell from 7.48 on clean paragraphs and 7.41 on ordinary controls to 1.01 with authored additions. Its forced-span F1 also fell from 91.25% and 90.66% to 75.14%. Both the choice of span and the decision to withhold contributed. [Per-input offsets, margins and timings](evidence/predictions.jsonl)

The forced-span probability diagnostic had Brier scores of 0.1642, 0.1646 and 0.3138 respectively (lower is better). In the authored condition's lowest probability bin, 298 questions had an average top-span probability of 3.10%, yet 56.04% of their top spans matched an accepted answer. The score assigns probability to one span location. Equivalent answer strings may have other locations. Every question here is answerable, which limits conclusions about a no-answer threshold on genuinely unsupported questions. [Five-bin calibration and emitted-answer precision](evidence/summary.json)

## Coverage and overlap

The official release contains 1,000 original questions. Seven clean inputs exceed 512 tokens. Among the remaining 993, 213 have no authored variant. Their clean baseline was 174/213 exact, with 86.25% mean F1. The full 993-question baseline was 790 exact, with 84.90% mean F1. Of 787 authored AddOneSent cases, 778 have matched clean, authored and ordinary inputs. Seven exceed the token limit and two lack an allowable donor within two tokens. All 778 questions have distinct question strings. [Sealed manifest](evidence/freeze.json) · [Exhaustive exclusion audit](audit/donor_exclusions.json)

The primary arms share 638 source paragraphs across 48 articles. Ordinary donors come from 356 paragraphs in different articles from their respective targets. The ordinary and authored input lengths match exactly on 769/778 items and differ by at most two tokens on the other nine. Both additions have median length 13 tokens. The authored sentence shares a content word with the question in 738 cases, and the ordinary sentence does so in zero. Ten authored additions contain a complete normalized accepted answer. [Input properties](evidence/input-properties.json)

| Sensitivity | Questions | Ordinary minus authored F1, points (95% question-bootstrap interval) | Newly wrong, addition-only answers after an exact clean answer, authored / ordinary |
| --- | ---: | ---: | ---: |
| All matched AddOneSent questions | 778 | 35.30 (31.99–38.66) | 38 / 1 |
| Exclude prior target IDs or paragraphs | 630 | 34.45 (30.60–38.37) | 31 / 1 |
| Also exclude prior donor paragraphs | 492 | 36.37 (31.97–40.68) | 29 / 1 |

Fourteen primary question IDs appeared in the earlier 384-question SQuAD2 control. Another overlap affected 148 primary instances drawn from 120 distinct earlier target paragraphs, including the 14 matching IDs. Of the primary controls, 183 use a donor from one of 76 earlier paragraphs. The additional donor-disjoint analysis was specified while inference ran, before reading outcomes. Thirty-five of 48 article titles appeared in the earlier control and account for 432 primary questions. On all 18 identical clean inputs across the broader 993 and earlier control, the two independent decoding implementations chose identical offsets. The largest margin difference was below 0.00000005, consistent with rounding in the earlier export. [Overlap addendum](SENSITIVITY.md) · [Independent replay](audit/results.json)

The full AddSent release supplied 2,560 authored variants. Of these, 2,533 had complete triples across 780 original questions. Twenty-two exceeded the length limit and five lacked a matched ordinary control. Giving each original question equal weight yields 84.54% clean F1, 84.12% ordinary F1 and 48.59% authored F1. Selecting the lowest emitted F1 among each question's eligible authored variants gives 37.64%. That last number uses the observed model outcomes to select variants. The AddOneSent primary is a subset of this release. Across all variants, 61/780 questions produced at least one new addition-only wrong answer after a clean exact match, versus one question under the ordinary controls. [Question-weighted and worst-variant results](evidence/summary.json)

## Execution and interpretation

The panel and selection code were published before the first model call. The worker evaluated **6,032 distinct question/passage pairs** covering 6,059 scored instances. Twenty-seven identical pairs were reused. It began inference at 11:16:51.713 UTC and completed the last call at 11:35:13.865 UTC on December 2, 2026. ONNX calls consumed 1,083.184 elapsed seconds and 2,163.417 process CPU seconds using two inference threads. The worker's total measured elapsed time, including initialization, tokenization, scoring span positions and durable writes, was 1,108.238 seconds. Public offsets and input IDs reproduce all 6,059 score rows from the official source bytes. A separately implemented auditor reproduced the primary scores, the two overlap sensitivities, and the new wrong-answer counts. [Public registration revision](https://github.com/scking21/rumbo/commit/cba75e378626eed93e09a15a46dbd0c65f21f342) · [Timing receipt](evidence/timing.json) · [Recovery and reproduction commands](RUN.md)

This measures one SQuAD-trained reader on publicly available, span-seeking English questions and deliberately question-related distractors. SQuAD model selection or training-history exposure remains possible. The ordinary controls use naturally occurring prose and differ in wording as well as relationship to the question. Some authored additions are implausible or ambiguous. Retrieval, source selection, open-ended generation, dialogue intent and product behavior require separate evidence. [Original study and data access](PROTOCOL.md) · [Pinned reader](https://huggingface.co/optimum/roberta-base-squad2/tree/db07770d7fa024df076e60947b445b0b3290f8eb)
