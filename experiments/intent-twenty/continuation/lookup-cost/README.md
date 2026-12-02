# How much is avoiding an incorrect direct answer worth?

On the 40 authored lookup challenges, the parameter check prevented eight unsupported reports and introduced nine unnecessary reviews compared with the previous helper. If those are the only two effects priced, the choice breaks even when one unsupported report costs **9/8 as much as one unnecessary review**. The answer depends on the consequences of acting and the burden of reviewing. These are hypothetical units of cost.

We also replayed seven ways to route a lookup. Give an exact outcome one point and charge a price between zero and one point for consulting the full conversation. The full-source judgment is the sealed first decision of an independent reader. We evaluated every threshold at which two policies tie. All scores and breakpoints can be rebuilt from the original forty-by-three lookup judgments and forty full-reader judgments. [Inputs and scoring definitions](../parameter/README.md) · [Results including 22 leave-one-source-situation-out checks](results.json)

| Number of reads per 40 questions | Method | Semantic matches | Whole-turn matches |
|---:|---|---:|---:|
| 0 | Previous helper alone | 21 | 21 |
| 0 | Broad check alone | 20 | 20 |
| 0 | Parameter check alone | 20 | 20 |
| 11 | Previous helper, full source upon review | 30 | 22 |
| 12 | Broad check, full source upon review | 30 | 22 |
| 28 | Parameter check, full source upon review | 38 | 30 |
| 40 | Full source for every question | 40 | 32 |

With the semantic endpoint, full reading wins when each read costs less than 1/6 of an exact answer. Between 1/6 and 8/17 the parameter check with review wins. Between 8/17 and 9/11 the previous helper with review wins. Above 9/11 the previous helper alone wins. Adjacent policies tie at each named boundary. The whole-turn endpoint changes that choice. The parameter check with review wins only between 1/6 and 9/28, after which the previous helper alone wins.

This is a post-hoc sensitivity analysis of one authored set. The same full-reader decision is reused whenever a simulated policy opens that source. A future reader might behave differently. We have no measured user price for an unsupported answer, review time, or a second model call. Unequal case frequencies in production would also change the thresholds.

From this directory, run `python3 -B replay.py --verify` to compare the seven policies and repeat the analysis after removing each of the 22 source situations.
