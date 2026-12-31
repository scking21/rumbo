# Does metric intent transfer to new wording?

A frozen rule-based parser identified the complete metric on 35/36 trial-author requests and 2/6 independently written requests disclosed after the parser freeze. On the independent requests, a phrase-dictionary baseline also scored 2/6. The arithmetic evaluator exactly matched all 106 hand-specified values and empty-denominator outcomes when given the intended plan. The remaining errors arose in interpreting the request.

## Task and data

The analyst answers one request about the currently selected site. Each synthetic site has a fixed registration roster, two cohorts (A/B), fast/slow service tiers and four calendar weeks. Each event represents one placed order with a user, week and fulfillment flag. All order counts include unfulfilled orders. Rates and shares use percent units. Absolute rate differences use percentage points. A request can specify cohort or week, and can name either cohort as the reference.

The metric catalog includes orders per registered or ordering user, fulfilled orders as a share of orders, users with a fulfillment as a share of registered or ordering users, and the mean of individual ordering users’ fulfillment percentages. Weekly totals can use mean or median and can include or exclude empty weeks. Cohort lift can pool orders or give each tier equal weight, then compute a point difference or a percent change against the reference cohort. An unspecified choice calls for a question when the competing definitions fit. The evaluator returns an undefined result for empty denominators, missing required tiers and relative changes against zero. Registered users and calendar periods still exist in an empty event window.

| Site | Registered / ordering | Weekly counts | Fulfilled fast A / B | Fulfilled slow A / B | Pooled A minus B | Equal-tier A minus B |
| --- | ---: | --- | --- | --- | ---: | ---: |
| North | 12 / 8 | 11, 5, 4, 0 | 2/2, 7/8 | 2/8, 0/2 | −30 pp | +18.75 pp |
| South | 10 / 6 | 9, 1, 4, 0 | 5/6, 2/2 | 0/1, 1/5 | +28.57 pp | −18.33 pp |

## Design and scoring

The trial author fixed 12 development and 36 additional case wordings, exact plans and rational outputs before implementing the parsers. The 36 are a disclosed same-author wording split and carry a substantial risk of vocabulary overlap. A second agent wrote six stakeholder-style requests with intended interpretations and no access to the parser or event counts. This agent supplied those requests after parser freeze. Their text is preserved in [blind-source.tsv](blind-source.tsv). The trial author translated their stated meanings to plans and calculated expected answers from event counts before running the blind set. There was no parser revision after disclosure. These are synthetic agent-written requests.

Each reader gets only the request text. All three share domain routing, a scope extractor and the same evaluator. The default reader chooses active users, pooled order rates, observed-week means and pooled point differences. The lexical baseline can express every metric through common phrases, asks when it cannot identify a required slot, and scores 11/12 on development. The candidate composes entity, denominator, aggregation, period support, tier weighting, scale and comparison direction from a broader rule vocabulary. Dictionary coverage and composition both differ between these two readers.

Each wording runs on both sites. Exact metric ID measures the aggregation choice, while exact plan additionally requires cohort, week and direction. On ambiguous requests, exact identification requires the appropriate clarification topic. Numerical accuracy uses absolute tolerance 10⁻⁹ in the requested metric's output units and includes every finite target, even if the reader asked. End-to-end success requires the complete plan and corresponding number, undefined outcome or clarification. A wrong-direction result requires an actual signed lift estimate with the opposite sign. Two site executions of one request share a parse.

| Wording set | Reader | Exact metric IDs per request | End-to-end site trials | Finite numbers | Undefined | Targeted questions | Unnecessary questions | Wrong direction / signed estimates returned |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Same author | Default | 11/36 | 22/72 | 19/54 | 6/6 | 0/12 | 0/60 | 6/12 |
| Same author | Lexical | 21/36 | 42/72 | 24/54 | 6/6 | 12/12 | 30/60 | 0/6 |
| Same author | Typed | 35/36 | 70/72 | 54/54 | 6/6 | 10/12 | 0/60 | 0/12 |
| Independent | Default | 2/6 | 2/12 | 0/8 | 0/2 | 2/2 | 0/10 | — / 0 |
| Independent | Lexical | 2/6 | 4/12 | 2/8 | 0/2 | 2/2 | 8/10 | — / 0 |
| Independent | Typed | 2/6 | 4/12 | 3/8 | 0/2 | 2/2 | 6/10 | — / 0 |

The same-author set has 12 signed site targets. The blind set has two. No reader produced a signed estimate for its blind cohort contrast. The default did return a percentage from the wrong family. Its sign was opposite the intended contrast on one site. When all readers receive the gold plan directly, the evaluator agrees exactly with all 88 determinate language-site cases and 18 additional arithmetic edge cases. The latter include a zero relative-change reference, a nonempty table missing a required tier, and an empty observed-week median.

## Independent failure trace

| Request | Intended response | Typed reader |
| --- | --- | --- |
| m1, orders per signup in A | 5/3 North and 7/5 South | Treated the four-week window as an instruction to aggregate by week and asked which statistic to use. |
| m2, B buyers’ personal rates | 62.5% North and 400/9% South | Computed the all-site ordering-user share with any fulfillment. The North number coincided with the target. |
| m3, median of four weekly counts | 4.5 North and 2.5 South | Both correct. |
| m4, B minus A with equal tier weights | −18.75 pp North and +55/3 pp South | Routed the comparison to the share parser and asked about user population. |
| m5, order share in week four | Undefined on both sites | Asked about population. The scope extractor also lacked the form “week four.” |
| m6, “Which cohort did better?” | Clarify the success measure | Asked which entity or rate to summarize. |

On the same-author set, the typed reader's only missed wording (H15) explicitly left the choice of enrollment versus purchaser list to an unspecified report owner. The reader selected purchasers. The blind failures show that a correct structured calculation can coexist with poor text-to-plan transfer. The six independent prompts establish specific counterexamples. Their size, authorship and shared schema limit generalization to real analytical requests.

## Replay

From this directory, run the following with Python 3.9+ and the standard library.

```sh
python3 -B study.py
```

The replay checks frozen input and parser hashes, verifies gold-plan arithmetic against literal fractions, and writes [scores.json](results/scores.json) and [predictions.tsv](results/predictions.tsv). Use `--out DIRECTORY` for a separate replay. The prediction file contains every plan, exact numerical result, clarification text and scoring flag. [cases.tsv](cases.tsv), [blind.tsv](blind.tsv) and [oracle_checks.tsv](oracle_checks.tsv) contain the expected values. The original data are in [users.csv](users.csv) and [events.csv](events.csv).
