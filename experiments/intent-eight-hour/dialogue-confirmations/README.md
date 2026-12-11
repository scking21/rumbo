# Recovering a changed slot from a short reply

On **1,293 SGD test dialogues** where a short user reply accompanied an implicit slot change, a text matcher using the preceding system utterance recovered **707 annotated values (54.7%)**. Looking back six utterances recovered **975 (75.4%)**. Previous state and current user words alone each recovered zero. The matchers had the named slot, the true previous state and an inventory of candidate value forms from other dialogues for that test service. With only the 24 frozen training shards and public schemas as its inventory, recovery fell to **176 and 222**. The primary difference versus keeping the prior state was +54.68 percentage points (95% dialogue bootstrap interval +51.97 to +57.31). [Frozen protocol](https://github.com/scking21/rumbo/blob/9771131ffb003ea15fdfa6a5720ecd0e61e11f05/experiments/intent-eight-hour/dialogue-confirmations/PROTOCOL.md) · [Primary outcomes](results/summary.json) · [Inventory sensitivity](inventory-sensitivity.json)

A learned reply gate reduced suggested updates after explicit rejection from **96/129 to 2/129** for the nearest-turn matcher. On **624 affirmative replies with unchanged annotated state**, it still proposed a value outside the prior aliases 242 times. In **115** cases it filled a slot absent from the current state, in **104** it returned another alias accepted in that state, and in **23** its prediction matched none of the listed aliases for a present slot. The binary assignment score counts all 242 as updates. Their implications for value correctness differ. [Classification audit](label-audit.json) · [Source definitions](LABEL-AUDIT.md)

## Evidence, mismatched turns and prior state

All methods receive the exact service and target-slot name. An ideal prior-state reader receives the previous USER-frame state for that service, including its known aliases. A short affirmative or indexical user act, an added or disjoint replacement value, and absence of all new aliases from the actual user wording define a positive. An immediately preceding proposal containing the correct answer is never an eligibility requirement. In fact, **369 positives had no valued immediate proposal for the named slot**. The chosen value appeared literally in the preceding system utterance in 841 cases and in one of the previous six utterances in 1,173. The favorable inventory represented an accepted value in 1,188 cases. [Frame counts](results/frame.json) · [Case IDs and prediction hashes](results/cases.json)

| Input and decision rule | Correct update / 1,293 changes | Wrong value / 1,293 | Kept prior / 1,293 | Proposed updates / 129 rejections | Proposed updates / 624 affirmative unchanged |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ideal prior state | 0 | 0 | 1,293 | 0 | 0 |
| Current user wording | 0 | 3 | 1,290 | 0 | 0 |
| Previous system text | 757 | 26 | 510 | 96 | 266 |
| Previous six utterances | 1,052 | 58 | 183 | 97 | 273 |
| Previous structured proposal | 919 | 3 | 371 | 90 | 264 |
| Previous system text with reply gate | 707 | 23 | 563 | 2 | 242 |
| Previous six utterances with reply gate | 975 | 52 | 266 | 2 | 248 |
| Previous structured proposal with reply gate | 861 | 1 | 431 | 2 | 238 |
| Mismatched system text with reply gate | 125 | 664 | 504 | 2 | 518 |
| Mismatched structured proposal with reply gate | 194 | 667 | 432 | 2 | 515 |

Adding five more utterances to the gated text matcher recovered 268 additional values without losing an existing exact match. It also increased wrong assignments from 23 to 52. Structured proposal values give a different tradeoff: the gated structured reader made one wrong assignment on changed cases and kept the old state on 431. Its inputs identify a slot and its canonical value in an OFFER, CONFIRM or valued REQUEST action. Of its 861 exact recoveries, **79** came from proposals whose normalized surface and canonical forms did not appear literally in the preceding utterance. The two methods have different access to source semantics. [Positive grounding audit](label-audit.json)

Swapping the preceding turn used a different dialogue on the same service, preserving whether the focused slot had a nonempty proposal in all 2,046 cases. The real user wording and prior state remained fixed. The authentic system-text matcher got 593 positives right that its mismatched counterpart missed; the mismatched version got 11 right that the authentic version missed. Prior turns can share a value, which accounts for some correct mismatched predictions. These swapped histories are a controlled intervention, not the rate at which a deployed agent would acquire false context. [Prediction pairs](results/cases.json)

## What the aggregate labels conceal

* **Earlier context can carry the referent.** In case `15_00092|4|Services_4|therapist_name`, a therapist was named in an earlier recommendation. The intervening exchange supplied contact details, and the short reply accepted the suggestion. The six-turn matcher recovered the name. The nearest-turn matcher could not.
* **Numeric equality can reward the wrong evidence.** In `4_00049|12|Restaurants_2|number_of_seats`, the immediately preceding system question restated the reservation time and date. The hour happened to equal the seat count recorded in the next state. The text matcher received exact-value credit despite the absence of the target-slot proposal. Across the benchmark, 705 of its 707 exact matches had a same-slot action or span supporting that value in the preceding system turn; two had no such grounding.
* **Simulator semantics can exceed the transcript.** In `12_00074|10|Buses_3|additional_luggage`, the booking confirmation did not state the baggage value. A structured action contained the negative value accepted by the state tracker. Reading it recovered the label without establishing that a person explicitly conveyed that preference.
* **A restatement can expand an alias list.** In `16_00066|6|Buses_3|departure_date`, the previous state described a day without naming the month. The confirming turn named the month and day, and the new state accepted both renderings. The proposed write counted as unnecessary under the previous-alias rule and as value-compatible in the current-state audit.

Examples were selected by hash within the indicated agreement/disagreement categories after the primary results. They are described in paraphrase. [Selection and diagnostic results](label-audit.json) · [Diagnostic implementation](label_audit.py)

## How far the result transfers

The positive set contains **1,219 additions** to previously empty slots and **74 replacements** with disjoint old and new aliases. Gated nearest text recovered 639/1,219 additions and 68/74 replacements. Six-turn text recovered 906 and 69, and gated structured proposals recovered 791 and 70. All 74 replacement pairs remained disjoint when checked against the independently observed alias-to-canonical mappings used by the text reader. Unrecorded synonyms could still exist. Only 132 positive cases had a service name appearing in the official training schema; 1,161 had unseen service names. Gated nearest text recovered 74/132 seen-service and 633/1,161 unseen-service values using the favorable other-dialogue inventory. [Subgroup counts](results/summary.json)

The following post-result check measures dependence on candidate availability. Every input apart from eligible value forms was kept fixed. Withheld-dialogue forms were excluded in the last two rows. Pooling by domain allows training mappings to cross service versions when slot names match.

| Inventory available to the text matcher | Gold represented / 1,293 | Nearest gated / 1,293 | Six-turn gated / 1,293 |
| --- | ---: | ---: | ---: |
| Public schema, training and other test-service dialogues | 1,188 | 707 | 975 |
| Public schema and exact-service training sources | 358 | 176 | 222 |
| Public schema and same-domain, same-slot training sources | 689 | 386 | 517 |

The text reader does not see the target dialogue's system grounding. It does benefit from value forms observed elsewhere, including other held-out dialogues in the primary arm. The structured reader receives the simulator's actual preceding proposal fields. The gate used only current wording, with 18,741 short training user turns, including 6,449 positive examples. It permitted an update on 1,185/1,293 positives, 2/129 rejections and 578/624 affirmative unchanged controls. An affirmative act alone cannot identify which of a proposal's several fields should enter the dialogue state. [Inventory sensitivity design](INVENTORY.md) · [Full alternate results](inventory-sensitivity.json)

The source population comprised 4,201 test dialogues and 42,297 user turns. Before applying the fixed disjoint dialogue buckets, there were 4,126 eligible positive target slots in 2,525 conversations, 1,544 eligible rejection-control slots in 557 conversations, and 9,901 eligible affirmative-unchanged slots in 2,471 conversations. Different strata can occur within the same original dialogue. Hash allocation and one-case sampling made the three scored cohorts disjoint. The controls specifically require a valued preceding proposal. For 101/129 rejection and 264/624 affirmative-unchanged controls, at least one proposed value differed from every old alias or the slot was empty. The gated text reader proposed updates on 2/101 and 231/264 respectively. These are enriched controls, not field prevalence estimates. [Complete eligibility counts](results/frame.json)

Rastogi et al. used a simulator to generate dialogue acts and state, and paid workers paraphrased the utterances. State transitions reflect that construction. This study measures support for an annotated slot value after an observed reply. It does not establish that a live requester authorized a consequential action, or that a real assistant can discover the relevant slot or map an unfamiliar phrase to the right service entity. [SGD paper and design](https://research.google/pubs/towards-scalable-multi-domain-conversational-agents-the-schema-guided-dialogue-dataset/) · [Dataset representation and annotation](https://github.com/google-research-datasets/dstc8-schema-guided-dialogue/blob/e852981ae34990f4358979625854259302feaa78/README.md)

## Data rights and replay

The authors release SGD under CC BY-SA 4.0. The 34 test shards, 24 training shards, two schemas, README and license are identified by exact Git blob IDs and byte lengths. The study publishes IDs, digests, aggregate measurements and source code. The public source dialogue text is reconstructed in a private cache. [Pinned release](https://github.com/google-research-datasets/dstc8-schema-guided-dialogue/tree/e852981ae34990f4358979625854259302feaa78) · [License](https://github.com/google-research-datasets/dstc8-schema-guided-dialogue/blob/e852981ae34990f4358979625854259302feaa78/LICENSE.txt) · [Source manifest](sources.json)

Run from this directory with Python 3.12 and the pinned numerical packages below. A second download of all 62 files and an alternate Python hash seed reproduced the three primary results byte for byte. An independent source verifier rebuilt the full frame, labels, inventory coverage and structured proposals; checked every donor; and rescored all 20,460 stored model outcomes and 390 aggregate count cells. The verifier does not independently refit the text gate. Separate fresh-cache replays cover the two post-result diagnostics. [Verifier](verify.py) · [Audit receipt](audit.json)

```sh
python -m venv /tmp/sgd-confirm-env
/tmp/sgd-confirm-env/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cache=/tmp/sgd-confirm-private
output=/tmp/sgd-confirm-replay
/tmp/sgd-confirm-env/bin/python study.py --cache "$cache" --out "$output"
/tmp/sgd-confirm-env/bin/python verify.py --cache "$cache" --results "$output" --output /tmp/sgd-confirm-audit.json
/tmp/sgd-confirm-env/bin/python label_audit.py --cache "$cache" --results "$output" --out /tmp/sgd-label-audit.json
/tmp/sgd-confirm-env/bin/python inventory_sensitivity.py --cache "$cache" --results "$output" --out /tmp/sgd-inventory-sensitivity.json
diff -qr results "$output"
cmp audit.json /tmp/sgd-confirm-audit.json
cmp label-audit.json /tmp/sgd-label-audit.json
cmp inventory-sensitivity.json /tmp/sgd-inventory-sensitivity.json
```
