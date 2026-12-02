# Replication across two seed ranges

The sign of the candidate's accuracy change matched in 20 of 20 experiments. Candidates improved aggregate accuracy on both runs in 18 experiments, declined in both in 1, and tied in both in 1.

Some aggregate improvements contained a family on which the baseline won in both runs. That occurred in 6 experiments: `04_alignment`, `07_dependencies`, `09_catalog_codes`, `12_redaction`, `15_csv`, `19_facets`. The final column shows the lowest family result in the extension. [Every family and paired count](comparison.json)

| Experiment | Earlier change, pp | Extension change, pp | Extension change weighting families equally, pp | Lowest extension family, pp |
| --- | ---: | ---: | ---: | --- |
| 01_units | +22.502 | +22.483 | +22.483 | inclusive_edge (+0.000) |
| 02_topk | -0.014 | -0.031 | +0.000 | shift_scope (-100.000) |
| 03_search | +27.391 | +27.342 | +27.374 | absolute (+0.000) |
| 04_alignment | +39.030 | +39.010 | +38.987 | availability_shift (-50.234) |
| 05_offers | +25.540 | +25.529 | +25.511 | discount_pivotal (+0.000) |
| 06_frequency | +23.098 | +23.101 | +23.105 | anchored_history (+0.000) |
| 07_dependencies | +2.418 | +2.365 | +2.394 | postposed_quorum (-50.136) |
| 08_rounding | +16.779 | +16.777 | +16.774 | direct (+0.000) |
| 09_catalog_codes | +2.855 | +2.857 | +2.857 | unseen_wording (-50.085) |
| 10_index | +0.000 | +0.000 | +0.000 | crowded (+0.000) |
| 11_budget | +32.648 | +32.648 | +32.666 | one_character_short (+0.000) |
| 12_redaction | +64.659 | +64.698 | +64.649 | relational (-0.556) |
| 13_conditions | +11.717 | +11.707 | +11.704 | single_control (+0.000) |
| 14_allocation | +14.359 | +14.349 | +14.334 | correction (+0.000) |
| 15_csv | +33.258 | +33.137 | +34.344 | subrange/unknown (-60.263) |
| 16_asof | +23.536 | +23.527 | +23.529 | advance_notice (+0.000) |
| 17_tradeoff | +7.144 | +7.178 | +7.175 | conditional_tie (+0.000) |
| 18_versions | +44.482 | +44.462 | +44.470 | numeric_control (+0.000) |
| 19_facets | +16.662 | +16.663 | +16.663 | idiomatic-spread (-100.000) |
| 20_changes | +27.819 | +27.828 | +28.027 | unchanged (+0.000) |

On 11 experiments the candidate never lost a previously correct answer across either run: `01_units`, `03_search`, `05_offers`, `06_frequency`, `08_rounding`, `10_index`, `11_budget`, `14_allocation`, `16_asof`, `17_tradeoff`, `20_changes`. This describes the tested generators and their registered cases. Real users can supply different language, goals and case frequencies.

Percentage-point changes compare candidate and baseline accuracy on identical inputs within each run. Equal-family weighting gives each named family the same weight within its experiment. Overlapping or related templates can make a family appear similar across runs. No independence across trials, real-world traffic weights, or model-level speedup is assumed. [Comparison method](README.md) · [Earlier run](../../results/README.md) · [Extension ledgers](../timed/README.md)
