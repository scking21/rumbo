# Selecting a replacement deployment configuration

Research agent `tw17_tradeoff` authored this offline experiment. A user requests a replacement among measured configurations. They may tolerate a loss in accuracy to gain speed, or ask for the cheapest configuration subject to both accuracy and p95 latency limits. A previous release appears alongside the current release to test the comparison reference. Prices are integer cents for equal-sized batches. The experiment selects a name or returns a specific question. It performs no deployment.

## Interpretation and scoring

Both policies parse the same request and table. They enforce inclusive thresholds without floating-point rounding and order eligible configurations using only the criteria the user authorizes. A secondary criterion matters only when the primary criterion ties. With two objectives and no priority, a configuration that minimizes both is justified. If the objectives disagree, the response asks which to prioritize. A residual tie asks the user to choose among the exact sorted names. If the feasible set is empty, the response asks which limit can change.

The comparator is a constraint-aware ranker that asks immediately about a missing accuracy-loss unit. The candidate tries both interpretations and asks only if they produce different actions. For example, from 80% accuracy a five-point loss allows 75%, whereas a 5% relative loss allows 76%. A 75.5% option might change which configuration to select, add an unresolved tie, or be irrelevant on account of cost. The public request explicitly asks for clarification only when the recommendation depends on it or a limit must change.

The independent oracle consumes the original numeric design before its conversion to public prose and the shuffled table. It computes observed loss and latency changes using exact rational arithmetic and checks each feasible option exhaustively against its peers. It never calls either reader, request parser or ranking routine. The campaign scores the entire action object, including the clarification field and tied option names where applicable.

## Cases and checks

Seven generated families vary current and historical measurements, table order, threshold, proposal costs, objective, tie structure and distractors. The transfer family uses retained accuracy and p95 as percentages of current measurements in place of allowable losses and increases. It places options on either side of the resulting discrete boundaries. Other families include inclusive endpoints, omitted units, single-objective ties with varying secondary instructions, unranked objectives and empty feasible sets.

Run `python -B evaluate.py` here to reproduce the checks. Each generated block had 2,048 distinct public inputs. The largest occupied 947 bytes in compact JSON. Both policies agreed with the oracle on every explicit-unit case in these blocks, including 576 transfer cases. All generated comparator errors were unnecessary questions when both readings selected the same replacement.

| Evaluation | Decisions | Comparator exact | Candidate exact |
| --- | ---: | ---: | ---: |
| Development, seeds 0–2047 | 2,048 | 1,893 | 2,048 |
| Fresh seeds 91000–93047 | 2,048 | 1,912 | 2,048 |
| Independently authored hand decisions | 14 | 12 | 14 |

The hand decisions include an ambiguity that changes the outcome from a unique selection to a tie, a common infeasible outcome under both interpretations, and a 94.5 ms ceiling with integer measurements. Reversing each hand table preserves every candidate decision.

## Limits

The input grammar, two admissible units and meanings of the comparison metrics are specified in advance. The transfer templates are disclosed and parsed explicitly. This checks arithmetic and decision semantics, with no estimate of generalization to unseen natural language. Measurements are exact, static and comparable across replacements. Confidence intervals, workload shifts, multiple traffic segments and rollback costs could change a production decision. The comparator and candidate share the ranker and differ only in their handling of unknown units, so the measured accuracy improvement isolates that decision.
