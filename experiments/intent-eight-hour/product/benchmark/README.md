# Public lookup comparison

This replay uses the published 24 historical, 40 first-challenge and 28 second-transfer questions, records and keys from PR 84. All three cohorts were public during development. The second-transfer label names the cohort in that PR. Scores here describe retests on known questions.

## Normal lookup

The `main` arm builds the shipped local package from `38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a`. The `candidate` arm builds from the same tree with the byte-pinned candidate `rumbo/scripts/record.py`. Each receives the natural question through the regular `lookup --question` command, with the normal 1,500-character default. No focus or source is supplied. Every displayed ID or pointer is opened once using `lookup --item`. The replay saves the ordered original rows and each complete exact read. Both phases run the source/Claude helper and the unpacked Codex-local helper. A separate event-log parser compares actual arguments, return codes, stdout and stderr between surfaces and reconstructs the returned packets.

Ranked candidates can include distractors. The counts distinguish warnings on a keyed record from warnings on other displayed records. The case key describes what an informed reader should do on the entire question. A warning on a distractor in an answerable case can be appropriate. Warning presence and absence on normal rows do not represent direct reports, refusals or final answers.

## Focused research reader

The `narrow` arm applies the complete published veto patch to its original frozen package inputs. Every packet is compared with PR 84's original output. The `narrow_plus_review` arm transplants the candidate's `_lookup_relation_review(question, quote)` and its new dependencies into this research runtime. It adds a review reason when the predicate fires. The researcher supplies focus, explicit source turns and a scope where the fixture specifies one. This arm tests what the warning would change if a downstream reader used it as an additional reason for review. The research-only routing rule and focused flags are outside the shipped command.

The focused joint endpoint requires the keyed action, exact current and ancestor IDs, and faithful quotations for every emitted row. The case is the unit. Running two local adapters verifies implementation parity. The paired observations do not double the number of independent cases. All direct reports must cite a matching whole user turn. Neither local subprocess surface measures how a live host agent might use the output.

## Offline replay

Use Python 3.12 and a clone containing the pinned commit. Substitute paths to the clone, the candidate runtime, its registered SHA-256 and a fresh output directory as appropriate.

```sh
python -B replay.py --repo /path/to/rumbo --stage baseline --out /tmp/relation-public/baseline
python -B verify.py /tmp/relation-public/baseline
python -B replay.py --repo /path/to/rumbo --stage candidate \
  --candidate /path/to/frozen/record.py --sha FULL_RUNTIME_SHA256 \
  --baseline /tmp/relation-public/baseline --out /tmp/relation-public/candidate
python -B verify.py /tmp/relation-public/candidate
```

`events.jsonl.gz` stores the raw subprocess traffic in the saved bundle. Fresh runs write the same logical `events.jsonl` stream uncompressed. `verify.py` accepts either format. `observations.json` stores the reconstructed packets, and `summary.json` lists the summaries and case-level changes. `receipt.json` records the input, package, runtime and output digests. Temporary project records and supplied sources are checked for identical names, bytes and modification times after all queries. Elapsed times and fresh run dates can vary across replays. The saved normalized packets and scores permit a deterministic comparison.

## Frozen replay result

At the default size the candidate added a review sentence on seven keyed unresolved rows in the 28-question cohort. These were the seven publicly documented misses. It added no warning elsewhere across the 92 questions. In both other cohorts, even the research-only downstream gate gave exactly the same actions as the earlier narrow reader. The three unsupported reports remaining on the 40-question cohort illustrate the limited coverage of these additional contrasts. The 28-question cohort's perfect combined research result is a development retest.

| Public cohort | Rows with added warning | Narrow joint | Narrow plus review joint | Unsupported direct reports before / after |
| --- | ---: | ---: | ---: | ---: |
| Historical 24 | 0 | 21/24 | 21/24 | 0 / 0 |
| First challenge 40 | 0 | 26/40 | 26/40 | 3 / 3 |
| Second transfer 28 | 7 | 21/28 | 28/28 | 7 / 0 |

`budget.py` separately checks the default reader's internal rendering at all integer budgets from 0 through 1,500 characters and five larger sizes for each public question. Among 138,552 combinations, both versions declined the same 12,250 insufficient budgets. The successful views comprised 118,046 byte-identical outputs and 8,256 with only an added review field. These are repeated rendering boundaries on the same 92 questions.

```sh
python -B budget.py --repo /path/to/rumbo --candidate /path/to/frozen/record.py \
  --sha 051ed4b98f2b437143da0bd8dfeabdcf1adc917ec24b22b02c18ad4c12c532a7
```
