# Sustained paired-input results

Tested **908,080 distinct seeds** in 11,351 serial batches. Credited time was 4.01840 hours. Observed batch time was 4.01840 hours and process CPU time was 4.00021 hours. The first batch began at 2026-12-01T10:00:10.337294+00:00; the last finished at 2026-12-01T14:01:40.236069+00:00.

Seeds ran contiguously from 2026120100 through 2027028179. There were 0 structural errors. Each seed builds a pair of alternatives and runs every eligible method on both. One structural pass means the two render calls returned text inside the cap, preserved their inputs, and, for source-only reversals, applicable record-only controls returned identical outputs.

A pair earns evidence credit when the two views differ and each contains its own correct reference value. The references are generated identifiers. This score cannot show that a renderer assigned the correct speaker, preserved every condition, or led a model to the right action. Target identifiers start with V, distractors start with D, and the retired-alias prompts and targets share the words current reference. A successful match need not involve following a replacement link. The human-language reader experiments directly assess recovery of the decision.

| Pair type | Method | Pairs | Passed structural checks | Distinguished with both values | Identical views | Mean ms per two renders¹ |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| named | active | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 5.25 |
| named | baseline | 181,616 | 181,616 | 68,689 (37.8%) | 112,927 | 2.19 |
| named | coverage | 181,616 | 181,616 | 126,034 (69.4%) | 55,582 | 2.44 |
| named | provenance | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 4.06 |
| named | query | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 3.89 |
| paraphrased | active | 181,616 | 181,616 | 11,872 (6.5%) | 169,744 | 3.27 |
| paraphrased | baseline | 181,616 | 181,616 | 17,931 (9.9%) | 163,685 | 2.22 |
| paraphrased | coverage | 181,616 | 181,616 | 143,629 (79.1%) | 37,987 | 2.42 |
| paraphrased | provenance | 181,616 | 181,616 | 176,894 (97.4%) | 4,722 | 4.06 |
| paraphrased | query | 181,616 | 181,616 | 17,743 (9.8%) | 163,873 | 3.64 |
| quote_scope | active | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 5.23 |
| quote_scope | baseline | 181,616 | 181,616 | 17,435 (9.6%) | 164,181 | 2.22 |
| quote_scope | coverage | 181,616 | 181,616 | 164,043 (90.3%) | 17,573 | 2.38 |
| quote_scope | provenance | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 4.07 |
| quote_scope | query | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 3.88 |
| retired_alias | active | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 5.28 |
| retired_alias | baseline | 181,616 | 181,616 | 25,350 (14.0%) | 156,266 | 2.24 |
| retired_alias | coverage | 181,616 | 181,616 | 141,256 (77.8%) | 40,360 | 2.39 |
| retired_alias | provenance | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 4.23 |
| retired_alias | query | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 3.90 |
| source_only | baseline | 181,616 | 181,616 | 0 (0.0%) | 181,616 | 2.22 |
| source_only | capture_record | 181,616 | 181,616 | 0 (0.0%) | 181,616 | 2.71 |
| source_only | capture_source | 181,616 | 181,616 | 181,616 (100.0%) | 0 | 3.55 |
| source_only | source_tail | 181,616 | 181,616 | 58,265 (32.1%) | 123,351 | 0.50 |
| source_only | user_tail | 181,616 | 181,616 | 58,265 (32.1%) | 123,351 | 0.46 |

¹ Timings include making isolated input copies and checking for mutation. The canonical CLI handler also performs temporary file I/O and validation. Values are local harness measurements.

The source-only pairs deliberately carry identical saved records and different user turns. A record-only method cannot distinguish those pairs. In the other scenarios the change is in the record itself. Caps vary among 350, 800 and 1,500 characters, with 9, 29, 52 or 81 items per record. Each batch earns the smaller of monotonic elapsed time and twice its process CPU time to limit credit for idle periods.

[Raw gzipped JSONL checkpoints](batches.jsonl.gz) · [Generator](../soak.py)
