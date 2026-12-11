# Single-turn wording interventions

The study rewrote one turn at a time in 24,000 disjoint dispatch histories. The held-out speech-act classifier originally misidentified 83,852 of 210,652 turns. 23,080 histories contained a misidentified turn.

For anchored replay, expressing one randomly chosen turn in familiar wording changed exact decisions by +3.43 [+3.19, +3.67] percentage points and needless reviews by -3.36 [-3.60, -3.13] points. The change in wrong assertions was -0.07 [-0.22, +0.08] points. The brackets give approximate 95% intervals.

## One selected turn per original

Each entry gives the paired percentage-point change and its approximate 95% interval across original histories. Positive values mean the named outcome became more frequent. The uniform sample chooses a turn before looking at its classification or answer. The mistyped sample requires an observed act error and uses the corresponding smaller denominator.

| Turn selection | Model | Text comparison | Exact decision | Wrong assertion | Needless review |
| --- | --- | --- | ---: | ---: | ---: |
| uniform | nearest_relation | familiar-original | +2.70 [+2.48, +2.92] | -0.18 [-0.32, -0.04] | -2.52 [-2.74, -2.31] |
| uniform | nearest_relation | same-original | +0.15 [-0.07, +0.38] | +0.00 [-0.14, +0.14] | -0.15 [-0.37, +0.07] |
| uniform | nearest_relation | familiar-same | +2.55 [+2.34, +2.76] | -0.18 [-0.31, -0.05] | -2.37 [-2.57, -2.16] |
| uniform | field_nearest | familiar-original | +3.25 [+3.00, +3.50] | +0.07 [-0.09, +0.24] | -3.33 [-3.56, -3.09] |
| uniform | field_nearest | same-original | +0.25 [-0.02, +0.52] | -0.04 [-0.21, +0.14] | -0.21 [-0.46, +0.03] |
| uniform | field_nearest | familiar-same | +3.00 [+2.76, +3.24] | +0.11 [-0.05, +0.27] | -3.11 [-3.34, -2.89] |
| uniform | anchored_replay | familiar-original | +3.43 [+3.19, +3.67] | -0.07 [-0.22, +0.08] | -3.36 [-3.60, -3.13] |
| uniform | anchored_replay | same-original | +0.24 [-0.02, +0.50] | -0.02 [-0.17, +0.12] | -0.22 [-0.47, +0.02] |
| uniform | anchored_replay | familiar-same | +3.19 [+2.96, +3.42] | -0.05 [-0.19, +0.09] | -3.14 [-3.37, -2.92] |
| mistyped | nearest_relation | familiar-original | +6.36 [+6.04, +6.69] | -0.68 [-0.88, -0.47] | -5.69 [-6.01, -5.37] |
| mistyped | nearest_relation | same-original | +3.57 [+3.30, +3.83] | -0.31 [-0.47, -0.14] | -3.26 [-3.51, -3.01] |
| mistyped | nearest_relation | familiar-same | +2.80 [+2.58, +3.02] | -0.37 [-0.53, -0.21] | -2.43 [-2.64, -2.22] |
| mistyped | field_nearest | familiar-original | +7.85 [+7.46, +8.23] | +0.01 [-0.25, +0.27] | -7.86 [-8.21, -7.50] |
| mistyped | field_nearest | same-original | +4.70 [+4.37, +5.03] | +0.25 [+0.03, +0.47] | -4.95 [-5.24, -4.67] |
| mistyped | field_nearest | familiar-same | +3.15 [+2.91, +3.38] | -0.24 [-0.41, -0.07] | -2.90 [-3.13, -2.68] |
| mistyped | anchored_replay | familiar-original | +8.65 [+8.28, +9.02] | -0.49 [-0.71, -0.26] | -8.17 [-8.53, -7.81] |
| mistyped | anchored_replay | same-original | +5.49 [+5.18, +5.81] | -0.28 [-0.45, -0.10] | -5.22 [-5.51, -4.92] |
| mistyped | anchored_replay | familiar-same | +3.16 [+2.92, +3.39] | -0.21 [-0.38, -0.04] | -2.95 [-3.18, -2.72] |

Familiar wording uses a different register represented in training. Same-register wording uses the other authored held-out phrasing for the same act. Each pair preserves the original stated participants, ticket, slot-bearing phrase, chronology and latent gold.

## Every originally misclassified turn

The counts below intervene separately on each turn. Changes in exact decisions concern anchored replay. Counts across turns may include the same original conversation multiple times.

| True act | Total turns | Mistyped | Familiar form fixed act | Same-register form fixed act | Exact gained | Exact lost | Wrong assertions removed | Wrong assertions introduced |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| commit | 24,885 | 15,581 | 15,581 | 9,323 | 4,467 | 109 | 111 | 883 |
| amend | 32,756 | 8,137 | 8,137 | 8,137 | 157 | 2 | 157 | 2 |
| offer | 37,903 | 23,600 | 23,600 | 7,842 | 803 | 60 | 507 | 214 |
| adopt | 13,266 | 6,651 | 6,651 | 3,334 | 260 | 1 | 40 | 49 |
| clear | 22,684 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| handoff | 13,434 | 3,370 | 3,370 | 3,370 | 127 | 32 | 84 | 59 |
| quote | 23,440 | 11,730 | 11,730 | 11,730 | 230 | 2 | 230 | 4 |
| condition | 21,413 | 4,391 | 4,391 | 878 | 101 | 0 | 144 | 0 |
| ask | 20,871 | 10,392 | 10,392 | 5,202 | 82 | 6 | 81 | 6 |

On 126,800 turns whose original and familiar wording both parsed to the true act, all three structured decisions were unchanged. On 97,862 turns about a different ticket, both interventions preserved every structured decision. These nulls check parser and scope invariance.

The interventions use the true act to construct meaning-preserving paraphrases. They explain how recognition errors can affect a decision in this generator. The finite template inventory, known slot dictionary, supplied initial owners and repeated authorship constrain transfer to other conversations. The intervals describe variation across generated histories and omit uncertainty about other authors or semantics.

In witness 2,560,000,013, a speaker offers two different bookings under the same option label and the ticket owner chooses that label. The original model asks for review. Rewording only the first offer makes it recognizable while the superseding offer is still missed. The model then asserts the older booking.

The witness file contains the first observed example of each listed outcome pattern in ascending seed and turn order. The full result digest includes both replacement texts and all three structured predictions for every manipulated turn.

Run the following from this diagnostic directory to regenerate the study.

```sh
python3 -B intervene.py verify
```
