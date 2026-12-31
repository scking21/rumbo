# Which clarification changes the next action?

When a question was required, choosing it by expected decision value produced mean total loss of **1.687**, compared with **1.705** for asking about the first unresolved slot and **1.713** for the most ambiguous slot. It selected a best available question under the actual responder law in 49 of 90 menu–environment combinations, given the same rule for acting on the answer. Its advantage over each simple baseline reversed when we removed the class-kit brief.

When proceeding immediately was allowed, the decision-value policy asked in 84 of 90 combinations. In 60 of those 84, asking cost at least as much as proceeding in expectation under the actual law. The policy reduced wrong actions from 60.9% to 45.9% but increased mean total loss from 1.547 to 1.688. These are results from six authored decision problems with supplied interpretations and loss tables. [Measured cells](results/cells.csv) · [Aggregates](results/summary.json)

## Comparison

Each brief supplies eight possible user intentions, three next actions and four candidate questions. A turn ends with one action after a yes, a no or an unavailable answer. An unavailable answer still costs effort. For example, the survey brief offers a row-level extract, a cross-tab or a theme digest. On its full menu, asking “Will you compare groups?” led to a cross-tab after yes and a row-level extract after no. In the ordinary condition that question averaged 1.000 total loss. The most ambiguous slot concerned row identifiers and averaged 1.439. [Scenario definitions](fixtures.py) · [Earlier ask-or-proceed comparison](../../../docs/intent-evaluation/README.md)

The selectors share a prior, estimated reply reliability and a next-action rule. After each possible reply, the rule chooses the action with the lowest posterior expected loss. First unknown follows listed order. Slot entropy chooses the yes/no proposition with greatest prior entropy. Action information maximizes the expected reduction in uncertainty about which action is ideal. Net decision value chooses the largest reduction in expected action loss after subtracting effort. This can favor a rare answer if it prevents a costly mistake. In the optional condition, every method asks its chosen question only if its nominal expected net gain is positive.

Mean loss uses the authored utility scale. Action loss is zero for the best action and ranges from one to eight for alternatives. Total adds the realized effort of asking. An error counts any action with positive loss, regardless of its severity. Selection regret measures extra *expected* total loss above the best feasible question under the actual law with the **same nominal rule for acting on a reply**. The privileged reference may also choose its next action using the actual law. It knows the response distribution and prior, and sees the individual answer only after choosing a question.

| Required question | Total | Action loss | Effort | Wrong action | Selection regret | Best available question |
|---|---:|---:|---:|---:|---:|---:|
| First unknown | 1.705 | 1.316 | 0.389 | 48.3% | 0.241 | 38/90 |
| Most ambiguous slot | 1.713 | 1.338 | 0.375 | 52.1% | 0.251 | 31/90 |
| Action information | 1.793 | 1.238 | 0.555 | 44.2% | 0.337 | 26/90 |
| Action information per unit effort¹ | 1.716 | 1.249 | 0.467 | 44.5% | 0.256 | 33/90 |
| Net decision value | **1.687** | 1.201 | 0.486 | 44.9% | **0.228** | **49/90** |
| Privileged reference | 1.284 | 0.952 | 0.332 | 43.9% | 0.000 | 90/90 |

¹ Added as a diagnostic after the primary run. We also added the fixed-decoder regret diagnostic to separate errors in selecting the question from errors interpreting the answer. Neither change affected the existing selectors or scores. Best-question counts admit equal expected losses. Exact integration under the evaluator law yields mean totals of 1.683, 1.695 and 1.706 for decision value, first unknown and slot entropy respectively. These exact values remove finite-draw noise for the specified simulator.

| Optional question | Total | Wrong action | Asked | Asked without positive net value |
|---|---:|---:|---:|---:|
| Proceed immediately | 1.547 | 60.9% | 0/90 | 0/90 |
| First unknown | 1.723 | 52.1% | 51/90 | 43/90 |
| Most ambiguous slot | 1.674 | 55.0% | 36/90 | 32/90 |
| Action information | 1.754 | 45.8% | 84/90 | 65/90 |
| Net decision value | 1.688 | 45.9% | 84/90 | 60/90 |
| Privileged reference | **1.118** | 47.6% | 27/90 | 0/90 |

“Asking without positive net value” compares each policy's proposed question and decoder against its own immediate action using the evaluator's prior, actual reply probabilities and mean effort. It measures the expected value before hearing the answer. An individual reply that confirms the intended action can still come from a valuable question. Every combination represents the same number of simulated encounters.

## Where the result changed

| Responder environment | Required decision value | Required first unknown | Required slot entropy | Optional decision value | Proceed immediately |
|---|---:|---:|---:|---:|---:|
| Ordinary mismatch | 1.359 | 1.501 | 1.542 | 1.364 | 1.529 |
| Changed mix of intentions | 1.555 | 1.565 | 1.544 | 1.588 | 1.587 |
| Busy responder | 2.148 | 2.049 | 2.052 | 2.111 | 1.525 |

- **Decision-equivalent uncertainty.** In the booklet brief, changing the orientation bit alone leaves every action loss unchanged. The most balanced slot can distinguish worlds that warrant the same next step. Among the 14 of 30 menus where *every* offered question could change the nominal action for some reply, the required-question losses were 1.565 for decision value, 1.727 for first unknown and 1.822 for slot entropy. These 14 menus form a descriptive subgroup.
- **Cost and ordering controls.** Ignoring effort when selecting the question raised required-question loss from 1.687 to 1.808. Assigning the same penalty to all mistakes during selection gave 1.728. Both still used the original action-loss table to act and to score outcomes. Reversing the listed order gave 1.914 for first unknown. The scored rankers break ties by stable question ID.
- **Domain sensitivity.** Compared with first unknown, decision value had lower required-question loss in three briefs, tied in one and had higher loss in two. Compared with slot entropy it won three and lost three. Its advantage over first unknown ranged from −0.053 to +0.082 when leaving out each brief in turn. This range describes sensitivity to the authored mix.
- **A case where asking hurt.** For the busy route reviewer, asking whether text-only navigation was required lowered the full-menu error rate from 44.9% to 43.0%. It raised total loss from 1.150 to 2.137. The best policy permitted to proceed immediately selected turn-by-turn text. The mandatory-question reference still had to spend effort in this environment.

## Evaluation and replay

One workshop-room pilot was excluded. The six test briefs each use new question text and action labels. Each is evaluated with all four questions and with each of the four possible three-question menus. We fixed the protocol, inputs, primary selectors, regime definitions and seed before the test run. No estimated parameters were fit to test outcomes. The same author designed the pilot, test briefs and simulator. [Protocol](PROTOCOL.md) · [Runner](run.py)

The selector sees the authored estimated counts, effort prices and a simple response model. The evaluator uses separately authored world counts. In the changed-mix condition each evaluator count is multiplied by its ratio to the corresponding estimated count before normalization. The evaluator draws unreliable replies conditional on the world, question and price. The busy condition adds 29 percentage points to the unavailable-answer probability, adds 11 points to the conditional wrong-answer probability, and multiplies base effort by 2.7. Other conditions use a 1.06 multiplier. Effort also varies by world and by a random factor from 0.75 to 1.25. Actual latent worlds, all potential replies and realized effort are withheld from the question selector.

Seed 814273 deterministically produces 1,000 latent draws per brief and environment, or **18,000 distinct draws** reused across policies and menus. The 90 equally weighted evaluation cells represent 30 menus across three environments. Scores average realized outcomes, and the reference law allows exact expected-risk checks as well. The runner verifies the reference decoder by enumerating all 27 ways to map a reply to an action for each available question. The 90 cells share six families of authored decisions. Repeated draws reduce simulation error without adding independent tasks.

Run these commands from this directory with Python 3.10 or later.

```sh
python3 -B run.py --pilot --out /tmp/rumbo-question-pilot
python3 -B run.py --out /tmp/rumbo-question-results
cmp results/cells.csv /tmp/rumbo-question-results/cells.csv
cmp results/summary.json /tmp/rumbo-question-results/summary.json
```

The CSV records each menu, selected question, resulting action for each answer, empirical outcome and exact expected costs. IDs are zero-based indices in the fixture. A question or omission of −1 means proceed directly or show the complete menu, respectively. The summary aggregates equal-weight cells by policy, domain, environment and decision-relevance subgroup.

The simulation assumes the hypotheses, candidate questions, action table and severity of each mistake are supplied correctly. Its priors, effort prices and responder behavior are illustrative. Discovering hypotheses, generating questions, estimating real user effort and interpreting open-ended replies would require separate evidence. Its decision-value results support a question-ranking mechanism under a specified cost model. The six settings and observed shift failures leave its usefulness in live handoffs open.
