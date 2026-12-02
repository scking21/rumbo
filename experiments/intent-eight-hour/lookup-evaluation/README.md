# The optional warning missed all 24 new mismatches

A new writer created 48 questions around 24 personal-assistant records. The candidate returned the same ranked evidence bytes as shipped main on every question. It raised no warnings on the 24 unsupported requests and no false cautions on the 24 supported requests. Each helper retrieved the target item first, with the complete recorded wording, on all 48. The seven warnings seen in the earlier public 28-question development cohort did not recur on this independently written challenge. [Public development replay](../product/benchmark/README.md) · [Original protocol](PROTOCOL.md) · [Full per-case grades](evidence/graded.jsonl)

| Normal lookup result | Shipped main | Frozen candidate |
|---|---:|---:|
| Correct warning on a mismatch | 0/24 | 0/24 |
| Missed warning on a mismatch | 24/24 | 24/24 |
| False caution on a supported request | 0/24 | 0/24 |
| Appropriate silence on a supported request | 24/24 | 24/24 |
| Correct warning decision | 24/48 | 24/48 |
| Both questions correct in a history | 4/24 | 4/24 |
| First-ranked whole quotation and exact item read | 48/48 | 48/48 |

There were zero paired gains, zero losses and zero additional displayed characters. All 48 exact ID responses were byte-identical between product versions. Every source response matched its packaged counterpart for the same arm and command. These fixtures have one current item, one complete quotation and no scope label. They measure whether the warning recognizes a mismatch after retrieval. They do not measure distracted ranking among competing items, downstream answers, or how a person uses a notice. [Raw stdout, stderr, arguments and timings for all 480 invocations](evidence/returns.jsonl)

## What the extra history bought the earlier research reader

The PR #84 narrow veto received each question, the supplied focus and every complete user turn. It explicitly returned `report` for **46/48** questions, comprising all 24 supported requests and 22 requests whose answers were absent. It correctly returned `review` for two mismatches, the missing sprout-tray count and an unconfirmed tram departure time. It produced zero unnecessary reviews, 26/48 correct actions and 5/24 wholly correct paired histories. It cited the target item and the exact user line(s) on all 48. These results concern a research-only action decision under richer inputs. The shipped and candidate lookups expose evidence rows. [Action and evidence grades](evidence/summary.json)

- The quote “I chose an ivory envelope for the Wren Supper invitation.” resolves the envelope-colour question. The same quote gives no colour for the paper inside. Both normal arms returned it silently for both questions, and the focused reader returned `report` twice. [Supported raw return](evidence/returns.jsonl#L31) · [Missed mismatch](evidence/returns.jsonl#L2)
- The quote “I chose to count trays with sprouts for my sprouting tally.” supplies a unit but no total. The focused reader returned `report` on the unit and `review` with `requested_detail_not_located` on the total. Both ranked outputs displayed the whole quote silently. [Unit](evidence/returns.jsonl#L22) · [Missing count](evidence/returns.jsonl#L5)

## Provenance and replay

The writer sealed the items and key at 09:57:35 UTC. The product owner froze the candidate at 10:03:03 UTC. The evaluator saw schema and the public description, smoke-tested one unrelated case, and froze the scorer at 10:05:40 UTC. Raw predictions were hashed at 10:06:24 UTC before the evaluator opened the key at 10:06:41 UTC. The sample has 16 mixed-label pairs, four all-supported pairs and four all-mismatch pairs. Its proportions come from the challenge design. [Data design](data/secret/DESIGN.md) · [Product freeze](../product/freeze.json) · [Scorer freeze](freeze.json) · [Prediction receipt](evidence/prediction-receipt.json) · [Scoring receipt](evidence/score-receipt.json)

From a clean clone containing base commit `38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a`, run this command with Python 3.12+, Git and POSIX `patch` installed.

```sh
python3 -B experiments/intent-eight-hour/lookup-evaluation/verify.py
```

The verifier checks both dataset manifests, applies the frozen patches in disposable trees, builds three local plugin ZIPs and invokes the source and extracted packaged CLIs. It compares every raw return, deterministic case field, grade and package hash against this run. The first measured batch used three workers, 0.85 seconds for setup and 33.03 seconds for 480 local subprocesses. Fresh latency and timestamps depend on machine load. [Runtime and package digests](evidence/prediction-receipt.json)

An isolated rerun of the documented command finished in 33.45 seconds. All three package hashes, all 480 raw returns and all per-case and aggregate grades reproduced. [Clean replay receipt](evidence/clean-replay.json)
