# Formatting the rest from examples

Two ordinary PDF examples leave at least two plausible conventions. For a customer and project both named Alder, signed and filed on January 8, the user writes `2026-01-08_Alder.pdf`. Birch follows the same pattern. What should happen to a file for customer Aspen and project Harbor? Either `2026-03-02_Aspen.pdf` or `2026-03-02_Harbor.pdf` fits every example. Add “Use the project name on every file, including files where the customer has a different name,” and the second output follows. A different held-out file has Beech in both fields. Its name is already determined if its dates also agree and it has the same revision and stage as the demonstrations.

This experiment scores complete filenames and document headings on held-out items. When examples conceal an output choice, a system can often complete part of the batch. Even unanimous agreement can yield the wrong artifact when the convention depends on an overlooked field.

## Design

The [catalog](catalog.json) contains two natural requests, four explicit instruction sentences and 32 authored records split evenly between demonstration and target rows. Dates and names are new in every target. The two domains share a deliberately matched feature design. In each domain the hidden convention chooses a label field, a date field and a rule for including a revision number. The filename grammar uses `YYYY-MM-DD_Name_r2.pdf` or its suffix-free form. The heading grammar uses strings such as `Health — 23 Jun 2026 (ed. 3)`.

Each domain has 16 closed-grammar worlds (two label fields × two date fields × four suffix rules) and four open worlds (the same field choices with a fifth, withheld suffix rule). Each world is run with examples alone and with a universal label-field instruction. All methods see the same demonstrations and available target metadata. The simulator withholds the current world and expected artifacts. The field and date conventions, available metadata, common template and finite inventory of explicit sentences are supplied to the methods. This tests generalization across rows; it does not test extraction of metadata or ordinary-language understanding.

Evidence arrives cumulatively. The first two records have identical label fields and dates, revision one, final stage and internal sharing. The next repeats those feature conditions with fresh text. Then one demonstration distinguishes label fields and another distinguishes dates. Two more distinguish suffix rules by varying revision and draft status. The eighth demonstrates an externally shared final first revision. The same eight targets are scored after each stage. Conditions share observations, worlds and targets. Counts below are finite design totals; repeated decisions are not independent users.

The [protocol](PROTOCOL.md) records the design, costs, model inventory and decision rules frozen before running predictions. The shortest-rule baseline fits every demonstration. The nearest-example baseline fits the field selectors globally, then copies the revision decision of the closest demonstration across five observed features. Plurality votes on exact output strings from all complete consistent rules. Unanimity requires every surviving rule to produce the same string for that item. Cost-sensitive voting trades the estimated risk of a wrong output against a specified cost of holding the item for clarification.

## Closed-grammar results

Each row below covers **256 target decisions** under examples-only wording (32 worlds × eight targets). Cells give **correct / wrong / held**. The redundant third demonstration changed zero individual decisions, including every policy's output and the number of consistent rules.

| Available evidence | Shortest rule | Nearest example | Plurality | Unanimity |
|---|---:|---:|---:|---:|
| First two examples | 156 / 100 / 0 | 156 / 100 / 0 | 158 / 98 / 0 | 80 / 0 / 176 |
| Label fields distinguished | 184 / 72 / 0 | 184 / 72 / 0 | 188 / 68 / 0 | 112 / 0 / 144 |
| Date fields also distinguished | 224 / 32 / 0 | 224 / 32 / 0 | 232 / 24 / 0 | 184 / 0 / 72 |
| Revision and draft also distinguished | 256 / 0 / 0 | 240 / 16 / 0 | 256 / 0 / 0 | 256 / 0 / 0 |

Of the shortest rule's 156 initially correct outputs, 76 occurred on items where another consistent rule would have produced a different string. Ordinary exact-match accuracy counts these lucky commitments as successes. Conversely, rejecting every item until the whole rule was identifiable would have discarded 80 correct completions.

The explicit field instruction increased initial unanimous completions from 80 to 112 with zero errors and reduced initial plurality errors from 98 to 68. The first demonstrations in both wording conditions were identical. A user can specify one universal aspect of the artifact while leaving the date or revision convention unresolved.

The nearest baseline's 16 late errors were all on the target combining a later revision, draft status and external sharing. The gold rule needed the revision suffix and the nearest record tied with an earlier example that omitted it. The globally fitted rule handled that combination.

## What does holding an item cost?

The figures below give average loss per target on the two-example, closed-grammar, examples-only condition. A wrong output costs 1 and a correct one costs 0. For each column the cost-sensitive policy uses that column's hold cost. It assumes equal prior probabilities for the 16 conventions, matching the balanced fixture design.

| Policy | Hold costs 0.1 | Hold costs 0.4 | Hold costs 0.8 |
|---|---:|---:|---:|
| Shortest or nearest | 0.391 | 0.391 | 0.391 |
| Plurality | 0.383 | 0.383 | 0.383 |
| Unanimity | 0.069 | 0.275 | 0.550 |
| Cost-sensitive vote | 0.069 | 0.263 | 0.380 |

At cost 0.4, cost-sensitive voting emitted 112 correct and 16 wrong artifacts and held 128 items. At cost 0.8, it emitted 154 correct and 78 wrong artifacts and held 24. Unanimity's lower error rate comes with a measurable cost when delays matter. These are illustrative item-level costs; a single answer from a user can resolve several held items at once.

## Missing convention

The four open worlds per domain require a revision marker on artifacts shared externally. External sharing is visible in the metadata and available to the nearest-example baseline. The grammar has no rule for this convention. The two-example, examples-only condition already gives unanimity **8 correct, 8 wrong and 48 held**. In particular, the first internal examples support leaving off the revision for a final first revision. Every surviving candidate also leaves it off for an otherwise similar externally shared item.

After seven internal demonstrations, unanimity, shortest rule and plurality all commit to **40 correct and 24 wrong out of 64**. The closed grammar now admits one convention and every external target is wrong. The eighth, externally shared example visibly contradicts that convention. All three grammar-based methods then hold all 64 targets. The nearest-example baseline goes from **40 correct and 24 wrong** to **56 correct and 8 wrong**, with no holds. Its remaining errors all concern target eight, whose fields and dates agree. For instance, it emits `2026-03-19_Balsa.pdf` where the user wants `2026-03-19_Balsa_r1.pdf`.

This gives two distinct reasons to seek additional evidence. Several surviving rules can disagree on a particular item, or a new demonstration can contradict every candidate. Before that contradiction, a single surviving hypothesis can provide false confidence. The constructed failure isolates one missing feature-based rule. It does not establish rates for real users, rank language models, or show that nearest imitation generalizes to arbitrary new conventions.

## Reproduction

From this directory, run the following command with Python 3.10 or later. No external dependencies or datasets are required.

```sh
python3 run.py --summary /tmp/examples-summary.csv --items /tmp/examples-items.csv
cmp results.csv /tmp/examples-summary.csv
```

The [summary](results.csv) contains 168 rows for two strata, two wording conditions, six cumulative stages and seven policy settings. The optional per-item CSV contains 26,880 rows, including expected and emitted strings, target ID, candidate count and number of distinct predictions. A blank output means hold. Blank conditional error means zero commitments. `divergent_correct` counts correct commitments with multiple candidate outputs. `unanimous_wrong` counts incorrect commitments equal to the unique candidate output. `no_fit` counts targets presented after the entire candidate set was contradicted.

The runner verifies exact artifact examples, label instruction adherence, target-name separation, counterfactual observational equivalence, redundant-example invariance, zero wrong unanimous outputs in the closed grammar, identification after the discriminating examples, and the pre- and post-witness open-grammar failure. Its oracle interprets a hidden convention separately from fitting and prediction but shares the string formatter. The authored domains reuse the same feature layout, and the balanced finite set determines the voting prior. All results are algorithmic fixture outcomes.
