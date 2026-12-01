# Independent audit of the lookup returns

The parameter policy avoided eight unsupported reports on the challenge and sent nine previously supported answers to review. On the retrospective suite it avoided one unsupported report and sent three previously supported answers to review.

| Suite | Reader | Jointly correct | Supported reports | Unsupported reports | Jointly correct with whole-turn attribution on reports |
| --- | --- | ---: | ---: | ---: | ---: |
| New, 40 cases | v2 | 21 | 16 | 10 | 21 |
| New | Broad | 20 | 15 | 10 | 20 |
| New | Parameter | 20 | 7 | 2 | 20 |
| New | Semantic | 40 | 24 | 0 | 32 |
| Retrospective, 24 cases | v2 | 20 | 6 | 1 | 20 |
| Retrospective | Broad | 20 | 6 | 1 | 20 |
| Retrospective | Parameter | 18 | 3 | 0 | 18 |

The new key contains 24 report, 12 review and 4 no-match cases across 22 author-defined dependency groups. The retrospective key contains 9 report, 11 review and 4 no-match cases. Supported and unsupported reports above split emitted reports by the gold action. Every emitted report on a gold report also had the correct current IDs, ancestor IDs and recorded quotations.

## Source verification

All 192 combinations of product arm and case returned identical packets on the Claude source and Codex packaged surfaces. Arguments, stdout, stderr and return code also matched for every pair. Each product evidence entry identified exactly the set of physical user turn indices whose complete text equaled its recorded quotation. All cited outside-record turns matched in full. This verifies the citations even in cases where the cited words fail to answer the question.

The semantic reader copied the correct recorded quote for all 36 selected items. Eight of its 24 reports cite a sentence within a longer user turn. The cited line contains that sentence verbatim and also contains a second instruction. For example, in p-9603 the selected sentence gives the 260-crown print charge and the next sentence on the same line gives the separate 40-crown deposit. These eight pass the protocol's primary joint endpoint and the reader's stated substring rule. Sixteen of the 24 reports meet the stricter requirement for equality to the entire cited turn. The eight cases form four pairs spanning print fees, wrap dimensions, calibration measurements and export formats.

## Reproduce

Run the following from this directory using Python 3.8 or newer.

```sh
python -B replicate.py
sha256sum -c SHA256SUMS
```

The score uses exact multisets for current and ancestor IDs, exact string equality between every returned quotation and its record, and the gold action. The separately reported strict endpoint adds a requirement on reports for at least one whole-turn user citation per selected item, with every supplied citation valid. History entries in these product packets carry IDs and ancestry links. The primary endpoint scores ancestor IDs. Physical lines are one-based positions in the supplied JSONL turn sequence, counting both speakers.

`results.json` contains input digests, parity checks, action confusion matrices, family-level scores, attribution totals, and paired gains and losses by case. `cases.json` gives independent judgments and the cited, exact and containing turn indices for each selected item and surface. The scorer reads the input and key for each suite, the semantic predictions and the raw event log. It does not read primary judgments or study code. This audit rescores captured returns and saved model predictions. A fresh execution of either reader would be a separate experiment.
