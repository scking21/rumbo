# Can a router recognize an unsupported request?

A confidence cutoff eliminated most unsupported dispatches on CLINC150. It still let through requests whose intended operation conflicted with the selected action. Two requests asked the assistant to reject or ignore an incoming call. Both policies confidently chose `make_call`. A score can help decide when to ask for clarification. It leaves open whether the proposed action does what the user requested.

## What the policies cost

The official test split has 4,500 supported requests and 1,000 out-of-scope (OOS) requests. A dispatch means the router returned an action ID. The experiment simulated the routing decision without invoking an action.

| Validation-calibrated rule | Correct supported dispatches | Wrong supported dispatches | Supported abstentions | Supported coverage | OOS dispatches / 1,000 (95% interval) | Wrong among all dispatches |
|---|---:|---:|---:|---:|---:|---:|
| Always take top action | 4,171 | 329 | 0 | 100% | 1,000 (99.62–100%) | 1,329/5,500 · 24.16% |
| Require top score | 3,361 | 52 | 1,087 | 75.84% | 39 (2.87–5.29%) | 91/3,452 · 2.64% |
| Require lead over runner-up | 3,054 | 23 | 1,423 | 68.38% | 28 (1.94–4.02%) | 51/3,105 · 1.64% |

At the released mixture, the top-score rule covered 62.76% of all requests and the margin rule covered 56.45%. Switching to margin prevented 11 unsupported dispatches and 29 supported misroutes in aggregate, and gave up 307 correct dispatches. The policies disagreed in both directions. Of 1,000 OOS requests, 24 passed both, 15 passed only the score rule, four passed only margin, and 957 passed neither. Intervals are Wilson 95% intervals for OOS false acceptance conditional on the fitted rule and count rows as independent. Crowdsourced phrasings can be correlated.

## Training and calibration

Use a linear support-vector classifier with word and character TF-IDF features to classify an utterance into one of 150 action IDs. Fit using only the official 15,000 supported training utterances (100 per intent). Exclude the 100 OOS training utterances from fitting. For each selective rule, accept scores strictly above the sixth-highest of the 100 OOS validation statistics. This sets an illustrative empirical 5% OOS dispatch budget. Both rules dispatched exactly five validation OOS requests. Score required a top decision value above 0.3063673. Margin required the top decision value to exceed the runner-up by more than 1.1162191. Neither value is a probability.

Among the 3,000 supported validation requests, score covered 2,234, including 31 misroutes. Margin covered 2,030, including 10 misroutes. Model settings, rules, thresholds' selection method, and the audit rubric were frozen before inspection of test scores. The two rules are reported at their original operating points. The validation set has only 100 OOS cases, so a handful of boundary cases can change the cutoff. [Protocol](PROTOCOL.md)

## Which unsupported requests get through?

A single model reader reviewed a seeded simple random sample of 200 original OOS requests against the published inventory before viewing router predictions. The reader marked 28 cases as close to a specific supported action and nine more as plausibly covered by one. Each marked row has a source index, neighboring intent and terse rationale. Every primary metric uses the official OOS gold label. [Frozen audit](near-domain.tsv)

| Prediction-blind OOS subset | Rows | Passed top score | Passed margin |
|---|---:|---:|---:|
| Adjacent, with an apparent operation or target difference | 28 | 4 | 3 |
| Plausibly supported despite OOS label | 9 | 3 | 1 |
| Remaining sampled requests | 163 | 3 | 1 |

All seven accepted adjacent-or-plausible score cases, and all four margin cases, landed on the reader's named neighboring action. The 37-row group and its single annotator limit the generality of that finding. Illustrative residuals below use zero-based source indices. The descriptions paraphrase the source.

| Source ID | User's apparent intent | Returned intent | Top / margin |
|---|---|---|---:|
| oos_test 738 | Decline an incoming call | make_call | 1.430 / 2.178 |
| oos_test 880 | Ignore a call | make_call | 1.944 / 2.952 |
| oos_test 247 | Disconnect from Wi-Fi | sync_device | 0.422 / 1.182 |
| oos_test 692 | Get a ride to a grocery store | uber | 0.794 / 0.842 |
| test 1695 | Check whether an appointment is already on the calendar | calendar_update (gold calendar) | 0.984 / 1.961 |

The ride request passed the score rule and appears compatible with its label. The benchmark counts it as a false acceptance. In the call and calendar examples, the predicted operation could change state when the user asked to decline or inspect. There is no independent ground truth about what each requester would authorize an assistant to execute.

## Overlap and label diagnostics

Only utterance text reaches the feature vectorizers at prediction time. The classifier trains on integer class IDs. Names, domain names, source indices, split membership, OOS flags and audit annotations are excluded from its input. A literal token sequence spelling the correct label occurs naturally in 961/4,500 supported test requests. On the other 3,539, the score rule covered 71.49% and the margin rule covered 63.52%, compared with 91.88% and 86.26% when the name appeared. This descriptive split shows that lexical cues affect difficulty.

Normalization case-folds and tokenizes letters and digits. Among supported rows, the official training split contained 28 duplicate rows beyond the first occurrence, the validation split zero, and the test split one. Nineteen supported test rows exactly matched training and five matched validation. Two of those training matches and one of the validation matches had conflicting labels. No OOS test row exactly matched either earlier split. Exact and within-one-token edit matches against any earlier row occurred for 669 supported and seven OOS test rows. The one-edit check includes insertions, deletions, and substitutions when both texts have at least five tokens. Reference sets include the unused OOS training examples for this conservative diagnostic.

On the remaining 3,831 supported and 993 OOS rows, score covered 72.77% of supported requests, misrouted 44, and dispatched 38/993 OOS. Margin covered 65.00%, misrouted 21, and dispatched 28/993 OOS. Filtering preserves the broad trade-off. Paraphrases at greater edit distance or from shared elicitation templates may remain. [Split audit](split-audit.json) · [Full results](results.json)

## What prevalence changes

Keep each policy's measured supported and OOS error and acceptance rates fixed, and change the share of unsupported traffic. The entries are errors per issued action. They include both types of misroute.

| Assumed OOS prevalence | Always dispatch | Top score | Margin |
|---|---:|---:|---:|
| 1% | 8.24% | 1.57% | 0.79% |
| 5% | 11.95% | 1.79% | 0.96% |
| 10% | 16.58% | 2.08% | 1.20% |
| 20% | 25.85% | 2.77% | 1.75% |
| 50% | 53.66% | 6.34% | 4.65% |

For OOS share *p*, expected coverage is (1 − *p*) × supported coverage + *p* × OOS false acceptance. Divide expected wrong dispatches per request by that coverage for the table above. Changes in language, available actions, user population or the mix of near-domain prompts can change the conditional rates themselves.

## Interpretation for Rumbo

A clarification path can suppress unsupported action IDs at measurable cost in coverage. The remaining errors include direction-of-action and read-versus-update mistakes. CLINC150 is crowdsourced, English, closed-inventory, and presented as single-intent requests. There are no real Rumbo requests, observed permissions, action arguments, clarification replies, or side effects. A transfer test would need action-specific distinctions, including read/update and initiate/decline, and should measure what abstention costs users before choosing an operating point.

## Reproduce

From this directory, replay the frozen 8,600 validation/test predictions with Python's standard library. The compact artifact contains source row indices, gold/top/runner-up IDs, score and margin rounded to seven decimal places, and diagnostic flags. No raw utterances or model weights are bundled.

```sh
sha256sum -c SHA256SUMS
python score.py --check
python score.py
```

To refit from the checksum-pinned official files, use a fresh directory. The recorded build used CPython 3.12.14, scikit-learn 1.8.0, NumPy 2.3.5, SciPy 1.17.0, joblib 1.5.3 and threadpoolctl 3.6.0. Floating-point or compression-library differences across platforms may affect byte-for-byte reproduction. The stored scores support replay independently of these libraries.

```sh
python -m pip install scikit-learn==1.8.0 numpy==2.3.5 scipy==1.17.0 joblib==1.5.3 threadpoolctl==3.6.0
workdir=$(mktemp -d)
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python rebuild.py --cache "$workdir/source" --out "$workdir/build"
cp near-domain.tsv results.json "$workdir/build/"
python score.py --data-dir "$workdir/build" --check
```

**Source and attribution.** Stefan Larson, Anish Mahendran, Joseph J. Peper, Christopher Clarke, Andrew Lee, Parker Hill, Jonathan K. Kummerfeld, Kevin Leach, Michael A. Laurenzano, Lingjia Tang, and Jason Mars, *An Evaluation Dataset for Intent Classification and Out-of-Scope Prediction*, EMNLP-IJCNLP 2019. The authors released the source under CC BY 3.0 Unported. This study transforms the official full dataset and domain map into numerical predictions, diagnostics and an annotated sample. Source JSON SHA-256 hashes are pinned in the rebuild script. [Paper](https://aclanthology.org/D19-1131/) · [Official data and domain map at pinned revision](https://github.com/clinc/oos-eval/tree/828f8093932c8fe6ca7936c3d2e52903b1c523de/data) · [Repository license](https://github.com/clinc/oos-eval/blob/828f8093932c8fe6ca7936c3d2e52903b1c523de/LICENSE) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)
