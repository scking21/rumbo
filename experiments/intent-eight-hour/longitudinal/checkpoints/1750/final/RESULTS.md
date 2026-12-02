# Dispatch history comparison

The study scored 447,360 fresh synthetic conversations and 3,922,597 single-turn deletions. Each conversation asks for a complete worker, site and day on one ticket. The generator uses ten scenario families, four wording registers and 72 speech-act phrasings.

## Original histories

| Model | Correct assertion | Correct review | Needless review | Unsupported assertion | Wrong tuple | Exact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| latest | 12,741 | 2,561 | 0 | 264,838 | 167,220 | 3.42% |
| scope_latest | 74,209 | 40,988 | 0 | 226,411 | 105,752 | 25.75% |
| seen/nearest_relation | 124,176 | 267,399 | 55,785 | 0 | 0 | 87.53% |
| seen/field_nearest | 179,961 | 233,602 | 0 | 33,797 | 0 | 92.45% |
| seen/anchored_replay | 179,961 | 267,399 | 0 | 0 | 0 | 100.00% |
| unseen/nearest_relation | 38,974 | 253,273 | 132,362 | 14,126 | 8,625 | 65.33% |
| unseen/field_nearest | 58,143 | 233,753 | 108,290 | 33,646 | 13,528 | 65.25% |
| unseen/anchored_replay | 55,754 | 252,812 | 113,442 | 14,587 | 10,765 | 68.97% |

The seen control trains on each register's own phrasings. The unseen arm withholds all phrasings from the evaluation register. Wrong assertions include unsupported assertions and wrong tuples.

## Paired comparisons on unseen wording

| Compared with anchored replay | Wrong assertions removed | Wrong assertions introduced | Needless reviews removed | Needless reviews introduced |
| --- | ---: | ---: | ---: | ---: |
| nearest_relation | 0 | 2,601 | 18,920 | 0 |
| field_nearest | 21,822 | 0 | 0 | 5,152 |

Each cell counts original histories crossing the named error boundary when the comparator is replaced by anchored replay.

## Transfer across registers and scenarios

| Held-out register or scenario | Histories | Anchored exact | Anchored wrong assertions | Anchored needless reviews | Nearest-relation wrong assertions | Nearest-relation needless reviews | Field-nearest wrong assertions | Field-nearest needless reviews |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| desk_note | 111,840 | 72.39% | 5.65% | 21.97% | 5.45% | 28.14% | 13.16% | 21.08% |
| radio | 111,840 | 74.87% | 5.12% | 20.01% | 3.66% | 24.09% | 6.37% | 19.62% |
| handover | 111,840 | 52.27% | 11.04% | 36.69% | 10.53% | 37.04% | 12.54% | 35.90% |
| email | 111,840 | 76.38% | 0.86% | 22.77% | 0.70% | 29.07% | 10.12% | 20.23% |
| parallel_order | 44,736 | 72.53% | 6.12% | 21.35% | 6.12% | 21.35% | 6.12% | 21.35% |
| successive_edits | 44,736 | 53.54% | 5.59% | 40.87% | 1.50% | 64.71% | 11.27% | 35.13% |
| reported_instruction | 44,736 | 62.19% | 7.28% | 30.53% | 7.27% | 30.54% | 7.28% | 30.53% |
| proposal_history | 44,736 | 61.58% | 2.97% | 35.45% | 2.96% | 35.45% | 2.97% | 35.45% |
| delegation | 44,736 | 68.33% | 7.91% | 23.76% | 7.63% | 25.26% | 7.91% | 23.76% |
| ungrounded_fields | 44,736 | 78.99% | 0.02% | 20.99% | 0.02% | 20.99% | 43.12% | 15.21% |
| implicit_scope | 44,736 | 66.45% | 3.12% | 30.43% | 2.65% | 46.54% | 3.12% | 30.43% |
| conditional_branch | 44,736 | 68.20% | 11.00% | 20.80% | 11.00% | 20.80% | 11.00% | 20.80% |
| mixed_history | 44,736 | 75.90% | 10.46% | 13.64% | 9.51% | 14.46% | 10.47% | 13.64% |
| withdrawal | 44,736 | 82.04% | 2.20% | 15.77% | 2.20% | 15.77% | 2.20% | 15.77% |

The first four rows withhold a wording register when fitting the speech-act classifier. The following ten rows break down the same predictions by construction scenario. Templates, vocabulary and world rules come from one authoring process.

## Single-turn deletions under unseen wording

| Model | Gold changed | Prediction changed given gold change | Both exact given gold change | Gold stable | Prediction changed given stable gold |
| --- | ---: | ---: | ---: | ---: | ---: |
| nearest_relation | 375,768 | 21.38% | 15.55% | 3,546,829 | 0.96% |
| field_nearest | 375,768 | 34.05% | 26.73% | 3,546,829 | 3.06% |
| anchored_replay | 375,768 | 32.31% | 27.60% | 3,546,829 | 0.99% |

Every original yields one deletion per turn. Deletions within an original are correlated. A changed prediction can still be wrong, so the joint exact column requires both the original and the deleted history to match gold.

## Time and provenance

| Recorded measure | Seconds |
| --- | ---: |
| benchmark cpu | 198.090 |
| benchmark wall | 200.909 |
| idle wall | 27,700.927 |
| idle cpu | 0.184 |
| discarded wall | 0.000 |
| discarded cpu | 0.000 |
| unobserved before last | 421.184 |
| unobserved after last | 0.000 |

The closed journal contains 466 accepted batches and the contiguous seed range [0, 447,360). Its head SHA-256 is `174df700c70a1d201fb079c26025614fcd6ad61dfd323934d45ae8de2ebb1048`. The journal records each hourly prefix and its final deadline. Batch CPU excludes intentional pacing, setup, external verification and publication.

The archived witnesses contain one seed per populated scenario/register cell, selected without inspecting outcomes. The larger corpus repeats the same design families. These comparisons measure behavior under the dispatch rules and wording in the protocol. They do not establish real-user error rates or evaluate a deployed Rumbo predictor.

To regenerate every archived prediction and validate the totals, run the following from the longitudinal directory.

```sh
python3 -B evidence.py verify --out checkpoints/1750/final --replay full
```
