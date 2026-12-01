# Precision checks corrected two of 27 factuality judgments

On 27 distinct SAMSum dialogues with human DiaSumFact annotations, ordinary full-dialogue readers matched the human sentence label on 24/27 (88.9%). Readers prompted to check the actor, modality, event type and status matched 26/27 (96.3%). Two judgments improved, and none regressed, an observed gain of 7.4 percentage points. The two changes concerned one missed error and one unwarranted flag.

| Outcome | Ordinary | Precision |
|---|---:|---:|
| Human errors detected | 8/10 | 9/10 |
| Human errors missed | 2/10 | 1/10 |
| Supported sentences accepted | 16/17 | 17/17 |
| False flags on supported sentences | 1/17 | 0/17 |
| Missing or malformed judgments | 0/27 | 0/27 |

Both prompts were correct on 24 sentences and wrong on one. Each of the two independently assigned reader panels contributed one improvement. The 14-dialogue panel had one shared error, while the 13-dialogue panel had none. [Paired counts and all 54 observations](results.json)

| Case | Human label | Ordinary verdict and cited turns | Precision verdict and cited turns |
|---|---|---|---|
| x39 | ERROR · EntE | OK · 4, 12, 13 | ERROR · 9, 12, 13 |
| x41 | OK | ERROR · 2 | OK · 2 |
| x50 | ERROR · PredE | OK · 1, 3, 4 | OK · 1, 3, 4 |

On x39 the precision reader detected a human-annotated entity error. On x41 the readers cited the same turn and disagreed about whether the sentence was supported. Both missed the annotated predicate error on x50 and cited the same three turns. The human labels and readers' reported turn numbers do not isolate the contribution of any individual check. [Source IDs and assignment](sample.json) · [Verbatim first judgments](first)

## What this transfers

The precision prompt was motivated by two failures observed on the first study's 32 dialogues. This study used all remaining 27 distinct eligible dialogues from the original draw. They had already supplied the first study's lexical-threshold calibration data. No lexical decision, score or threshold entered the present comparison. All four native readers had fresh contexts, received only their own packet, and saw no failure examples. Each condition covered the identical full dialogues and generated claims, spanning 4–28 turns with a median of 12. Four packet hashes were frozen before reading began. All 54 first responses were sealed before scoring access to human labels. [Frozen protocol](PROTOCOL.md) · [Matched-sample audit](allocation-audit.json) · [Closure](closure.json)

Only two pairs changed judgment. There were two readers per condition, one vote per case per condition, and no repeat measurements of reader variation. The intervention bundles four checks. Neither observed fix establishes that readers would recognize the two original failure types consistently. The data support further testing against the same competent ordinary prompt on a larger independent sample. [Reproducible offline scoring](README.md)
