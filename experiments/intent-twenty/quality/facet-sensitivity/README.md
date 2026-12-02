# When unqualified search filters can span different children

Changing the default for unqualified requests reversed the observed ranking on 1,350 fresh catalogs. The listing-wide estimate was −4.37 percentage points, with a 95% interval that includes zero. On the 1,190 explicit requests, the candidate gained 156 cases requiring one child and 68 cases with scope corrections. It lost all 144 cases that used an idiom to permit collecting features across children.

## Paired outcomes

Gains count inputs on which only the candidate passed. Losses count inputs on which only the baseline passed. Differences and intervals are in percentage points.

| Input | Scoring | Seeds | Baseline passed | Candidate passed | Gains | Losses | Difference | 95% interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Overall | Original, same child by default | 1350 | 987 | 1206 | 363 | 144 | +16.22 | [+11.52, +20.84] |
| Overall | Listing-wide default | 1350 | 1126 | 1067 | 224 | 283 | -4.37 | [-9.18, +0.46] |
| Overall | Set-valued | 1350 | 1126 | 1206 | 224 | 144 | +5.93 | [+1.68, +10.13] |
| Explicit | All three rules | 1190 | 966 | 1046 | 224 | 144 | +6.72 | [+1.96, +11.44] |
| Implicit | Original, same child by default | 160 | 21 | 160 | 139 | 0 | +86.88 | [+77.01, +92.25] |
| Implicit | Listing-wide default | 160 | 160 | 21 | 0 | 139 | -86.88 | [-92.25, -77.01] |
| Implicit | Set-valued | 160 | 160 | 160 | 0 | 0 | +0.00 | [-2.70, +2.70] |

The public wording left scope implicit on 160 of 1,350 inputs. On 139 of those inputs, the scope choice changes which listings qualify. The other 21 have one requested facet. Both whole-answer readings and a targeted scope question pass the set-valued rule when the listing sets differ. Neither policy asked on these inputs.

## Families

Each entry gives the paired difference in percentage points and its 95% interval. Parentheses in the last column give the original gains and losses. Every family except “unspecified” produces the same paired outcomes across scoring rules.

| Family | Seeds | Original | Listing-wide | Set-valued | Original gains, losses |
| --- | ---: | ---: | ---: | ---: | ---: |
| correction | 135 | +50.37 [+37.27, +60.26] | +50.37 [+37.27, +60.26] | +50.37 [+37.27, +60.26] | (68, 0) |
| idiomatic-spread | 144 | -100.00 [-100.00, -94.01] | -100.00 [-100.00, -94.01] | -100.00 [-100.00, -94.01] | (0, 144) |
| local | 156 | +100.00 [+94.46, +100.00] | +100.00 [+94.46, +100.00] | +100.00 [+94.46, +100.00] | (156, 0) |
| no-match | 178 | +0.00 [-2.43, +2.43] | +0.00 [-2.43, +2.43] | +0.00 [-2.43, +2.43] | (0, 0) |
| no-split-witness | 139 | +0.00 [-3.10, +3.10] | +0.00 [-3.10, +3.10] | +0.00 [-3.10, +3.10] | (0, 0) |
| scope-question | 136 | +0.00 [-3.17, +3.17] | +0.00 [-3.17, +3.17] | +0.00 [-3.17, +3.17] | (0, 0) |
| single | 166 | +0.00 [-2.61, +2.61] | +0.00 [-2.61, +2.61] | +0.00 [-2.61, +2.61] | (0, 0) |
| spread | 157 | +0.00 [-2.75, +2.75] | +0.00 [-2.75, +2.75] | +0.00 [-2.75, +2.75] | (0, 0) |
| unspecified | 139 | +100.00 [+93.79, +100.00] | -100.00 [-100.00, -93.79] | +0.00 [-3.10, +3.10] | (139, 0) |

Equal weighting gives each of the nine designed families one ninth of the total, regardless of how many sampled seeds landed in it.

| Scoring | Equal-family difference (pp) | 95% interval (pp) | Positive / negative / tied families |
| --- | ---: | ---: | ---: |
| Original, same child by default | +16.71 | [+10.46, +21.47] | 3 / 1 / 5 |
| Listing-wide default | -5.51 | [-10.74, +0.28] | 2 / 2 / 5 |
| Set-valued | +5.60 | [-0.14, +10.87] | 2 / 1 / 6 |

## Two replayable disagreements

Input 5, unspecified. “Show me courses with evening start, tutor hours and captions.” The baseline returns C22, C50, C81. The candidate returns C81. The request omits a scope instruction, so either listing set is admissible under set-valued scoring.

Input 7, idiomatic-spread. “Find hotels with twin bedding and cooking corner. If the first room only ticks some boxes, the others can cover the rest.” The baseline returns L24, L56, L57. The candidate returns L56. The requester explicitly permits collecting amenities from several children. The broader answer is correct under all three rules.

## What the intervals cover

Each seed supplies both predictions. The seed intervals combine exact binomial Clopper–Pearson bounds on gain and loss probabilities with a Bonferroni correction, giving conservative 95% paired risk-difference coverage under independent draws from this fixed generator. The equal-family interval uses simultaneous bounds across all 18 family gain and loss rates before averaging. Exact conditional two-sided sign tests and the complete four-outcome counts are recorded in results.json. The family sign tests apply only under a hypothetical exchangeable-family model. These nine families were designed. They provide no random sample of real-world query types.

The generator plants split-only witnesses in all unqualified multi-facet catalogs. Family weights, alias coverage, and the frequency of those witnesses control the overall difference. A set-valued pass represents an admissible response. It does not measure utility, clarification cost, or which reading a particular user preferred. No human judgments or latency comparisons were collected.

## Replay

The frozen protocol, source SHA-256, seed derivation, and scoring rules are in [protocol.md](protocol.md). [rows.jsonl.gz](rows.jsonl.gz) stores each full input, original and alternative references, admissible outputs, predictions, and paired score bits in the order declared in [results.json](results.json). [run-receipt.json](run-receipt.json) and [verification-receipt.json](verification-receipt.json) record the same uncompressed-stream and table hashes. To regenerate every row, check it byte-for-byte, and recompute the tables, run the command below. Replay used Python 3.12.14 and SciPy 1.17.0.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 nice -n 15 python -B evidence.py verify --lane /path/to/experiments/intent-twenty/lanes/19_facets/experiment.py
```

The original lane's independent quality audit (experiments/intent-twenty/quality/part-c.md) identified the ambiguous same-child default on development seed 1. The sensitivity protocol was frozen before the 1,350 new seed draws. Neither predictor was changed.
