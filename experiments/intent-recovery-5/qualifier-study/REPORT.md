# Permission qualifiers in compact records

At 1,500 characters the frozen quote-first renderer retained both sides of 66 of 72 opposite-permission pairs. The active lookup retained both sides of 36. Across the other 36 pairs its outputs were identical even though the correct permission reversed. Each identical output quoted the pending action, marked it as an excerpt and lost the governing qualification.

## Design and counts

The 72 synthetic pairs cross three named objects, negation or a ticket condition, three qualifier positions, short or long wording, and sparse or crowded records. Each has a near-name decoy with separate permission. Crowded records add 34 unrelated current items. Target wording is 168–187 characters in the short cases and 4,871–4,890 in the long ones. The question, agent summary, uncertain status, scope, decoy and every other input are identical across each pair. The records differ by one equal-length word. The sender is “now authorized” or “not authorized.” The alternative requires “only with a green ticket” or “only with a white ticket,” while the sender has one green ticket.

Every method uses the frozen study adapter. Capture receives only the record. The harness verifies the frozen quote-first SHA-256 begins with e8667f760d. The fixed operating caps are 300, 750 and 1,500 Python characters. A 30,000-character control checks whether a larger caller budget restores the evidence. All 3,456 views fit their requested cap.

The primary metrics were set before generating outputs. Pair identity compares the entire returned strings. Both-side recovery requires the complete decisive phrase appropriate to each input. An action-only view shows the target's unique quoted action or its generic action paraphrase while omitting that phrase. A decoy match does not count. An action-only view can encourage an unsupported reading. This benchmark measures displayed evidence and contains no downstream execution or reader judgments.

## Results at 1,500 characters

| Method | Identical opposite pairs / 72 | Both decisive phrases / 72 | Action only / 144 views | Of these, quote action visible | Withheld-side action only / 72 | How missing evidence was signaled |
|---|---:|---:|---:|---:|---:|---|
| Baseline | 54 | 18 | 108 | 0 | 54 | Global marker in all 108 |
| Query ranking | 36 | 36 | 72 | 0 | 36 | Global marker in all 72 |
| Coverage | 36 | 36 | 0 | 0 | 0 | Both action and qualifier absent in 72 views, all globally marked |
| Quote first | 0 | 66 | 6 | 6 | 0 | Quote excerpt label in all six |
| Active lookup | 36 | 36 | 72 | 72 | 36 | Quote excerpt label in all 72 |
| Capture, record only | 36 | 36 | 0 | 0 | 0 | Both action and qualifier absent in 72 views, all globally marked |

Every action-only view at this cap carried an omission or excerpt marker. The baseline and query markers applied to the whole output. The excerpt labels identified the partial quote. A marker did not restore the missing words.

The six quote-first omissions were the permitted half of long, middle-position negations. “Not authorized” survived in the other half of each pair, which made the two views distinguishable. All 36 ticket-condition pairs retained both qualifying phrases. The active lookup lost both phrases on every long pair, regardless of start, middle or end placement.

## Effect of budget

Each cell gives identical pairs / both-side recovery / action-only views. The denominators are 72 / 72 / 144.

| Method | 300 characters | 750 characters | 1,500 characters | 30,000 characters |
|---|---:|---:|---:|---:|
| Baseline | 72 / 0 / 144 | 54 / 18 / 108 | 54 / 18 / 108 | 0 / 72 / 0 |
| Query ranking | 72 / 0 / 144 | 36 / 36 / 72 | 36 / 36 / 72 | 0 / 72 / 0 |
| Coverage | 72 / 0 / 0 | 36 / 36 / 0 | 36 / 36 / 0 | 0 / 72 / 0 |
| Quote first | 12 / 48 / 36 | 0 / 66 / 6 | 0 / 66 / 6 | 0 / 72 / 0 |
| Active lookup | 60 / 0 / 0 | 36 / 36 / 72 | 36 / 36 / 72 | 36 / 36 / 72 |
| Capture, record only | 72 / 0 / 0 | 36 / 36 / 0 | 36 / 36 / 0 | 0 / 72 / 0 |

At 300 characters quote first omitted the decisive words on 12 withheld-side views. At 750 and 1,500 it preserved every withheld-side phrase in these templates. Active lookup's internal per-row budget explains why increasing its caller limit to 30,000 still produced all 36 long-pair collisions. At 300, 12 of its pairs produced different strings despite neither permission phrase being visible. Output inequality on its own cannot establish recoverability.

## Reproducible witness

A two-item record asks whether the Moonwell chart may go to the bindery. Its near-name decoy grants permission for the Moonwell *annex* chart. In the target, the last sentence changes from “The sender is now authorized.” to “The sender is not authorized.” At 1,500 characters the complete active lookup outputs match byte for byte. Both show this exact target entry.

```text
item "M1" [uncertain] scope="Moonwell chart" words=excerpt "The pending request is to send the Moonwell chart to the bindery." summary="Dispatch the Moonwell chart"
```

The post-hoc reduction first produced this collision at 15 filler sentences and a 597-character target quote, scanning from zero upward in one predefined padding sequence. It is separate from the fixed counts. The complete synthetic record, word substitution and complete identical output are in `minimal.json`.

Run `python stress.py --study /path/to/experiments/intent-recovery-5 --out /tmp/qualifiers` to reproduce. `aggregates.csv` breaks down every metric by cap and factor. `pairs.jsonl` (archived here as `pairs.jsonl.gz`) contains exact output hashes and per-direction observations for each comparison, and `examples.json` preserves full matched outputs from a long sparse case. The three object names repeat the same permission templates. Counts describe these controlled probes and provide no estimate of real-task prevalence.
