# What happens when 15 intent routes disappear?

With banking removed, ranking the available routes before applying the margin cutoff recovered **8 of 1,275** previously held requests for services that still existed. With small talk removed, it recovered **28 of 1,305**. Each recovery picked the correct retained label. The small-talk comparison also turned **1 of 975** useful holds on the original out-of-scope test into a wrong dispatch. In every changed margin decision, the winning label stayed the same. Removing its runner-up widened the lead enough to cross the fixed cutoff.

An independent investigator selected the two domains from the public CLINC150 intent list before seeing predictions. Each run removed one complete 15-label domain while retaining the other 135 labels. The model and both thresholds came from the primary experiment. The refit matched the published winner, runner-up, top score, margin and gold label on all 5,500 test utterances and reproduced the primary counts under all three operating rules. The registered simulation ran once on December 1, 2026, from 20:00:00 to 20:00:36 UTC. Offline replay finished at 20:00:40 UTC. [Registration](../registered/catalog-2pm.json) · [Original routing study](../../out-of-scope/README.md)

## Outcomes with availability enforced

**Late veto** turns an unavailable winning dispatch into a hold. **Early mask** ranks only the 135 available candidates and recomputes confidence before deciding whether to dispatch. In the table each cell reads **late veto → early mask** for the same utterances. The score rule requires a winning decision score above 0.3063673. The margin rule requires a lead over the runner-up above 1.1162191. The always-dispatch control accepts the top-ranked candidate.

| Removed domain | Gate | Retained correct / 4,050 | Retained wrong / 4,050 | Retained holds / 4,050 | Removed wrong / 450 | Native OOS wrong / 1,000 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Banking | Always | 3,759 → 3,761 | 280 → 289 | 11 → 0 | 24 → 450 | 927 → 1,000 |
| Banking | Score | 3,043 → 3,043 | 43 → 43 | 964 → 964 | 4 → 4 | 38 → 38 |
| Banking | Margin | 2,759 → 2,767 | 16 → 16 | 1,275 → 1,267 | 2 → 2 | 26 → 26 |
| Small talk | Always | 3,742 → 3,748 | 296 → 302 | 12 → 0 | 7 → 450 | 846 → 1,000 |
| Small talk | Score | 3,000 → 3,000 | 49 → 49 | 1,001 → 1,001 | 0 → 1 | 36 → 36 |
| Small talk | Margin | 2,723 → 2,751 | 22 → 22 | 1,305 → 1,277 | 0 → 0 | 25 → 26 |

A hold on a retained request is unnecessary. A hold on a removed request or on a native out-of-scope (OOS) request is useful. In those last two columns, every item other than a wrong dispatch was a useful hold. For example, the margin rule held **448/450** removed banking requests under each guard. It held **450/450** removed small-talk requests under each guard. When accuracy is conditioned on commitments among retained requests, the banking margin result was **2,759/2,775 → 2,767/2,783** and the small-talk result was **2,723/2,745 → 2,751/2,773**. [All stratum rates and commitment denominators](results.json)

## Decisions changed by ranking earlier

Each denominator below contains only the late-veto holds in that stratum. On retained requests the first two numbers count correct and wrong reopenings. On removed and native OOS requests every reopening is a wrong dispatch. In all six catalog and gate comparisons, early masking kept every existing late-veto dispatch and emitted the same label on it.

| Removed domain | Gate | Correct, wrong / late holds on retained requests | Wrong / late holds on removed requests | Wrong / late holds on native OOS |
| --- | --- | ---: | ---: | ---: |
| Banking | Always | 2, 9 / 11 | 426 / 426 | 73 / 73 |
| Banking | Score | 0, 0 / 964 | 0 / 446 | 0 / 962 |
| Banking | Margin | 8, 0 / 1,275 | 0 / 448 | 0 / 974 |
| Small talk | Always | 6, 6 / 12 | 443 / 443 | 154 / 154 |
| Small talk | Score | 0, 0 / 1,001 | 1 / 450 | 0 / 964 |
| Small talk | Margin | 28, 0 / 1,305 | 0 / 450 | 1 / 975 |

The score rule gained zero correct retained dispatches in either catalog. With small talk removed, the request “what is some trivia about the weather” had the unavailable gold label `fun_fact`. Its replacement winner `weather` scored 0.3301328 and passed the score cutoff (official test row 312). The additional OOS margin error came from row 557 of the official OOS test. Removing runner-up `greeting` raised the unchanged winner `vaccines` from a margin of 1.1059406 to 1.2323790. Both examples use the official gold labels. [Keyed decisions](decisions.tsv.gz)

## Exposure with the full catalog

These counts are attempts to emit any unavailable label while the original 150-label router still has access to it. Both guards emitted **0/5,500** unavailable labels in every catalog and gate comparison. Early unconditional routing nevertheless sent **450/450** newly unsupported requests to a wrong available label in each catalog. Late veto sent **24/450** in banking and **7/450** in small talk.

| Removed domain | Gate | Retained gold / 4,050 | Removed gold / 450 | Native OOS / 1,000 |
| --- | --- | ---: | ---: | ---: |
| Banking | Always | 11 | 426 | 73 |
| Banking | Score | 2 | 321 | 1 |
| Banking | Margin | 2 | 298 | 2 |
| Small talk | Always | 12 | 443 | 154 |
| Small talk | Score | 0 | 364 | 3 |
| Small talk | Margin | 0 | 332 | 3 |

These are English, single-intent CLINC test requests under two specified catalog changes. All outcomes measure simulated label emission. Small-talk labels represent conversational responses. Traffic prevalence, real operations, permission enforcement and how a user responds to a hold are outside the measured outcomes.

## Reproduce the comparison

Run this command from the repository root. It checks the registered runner and recalculates every arm decision and paired count from the saved 150-column score vectors. The replay uses Python 3.10+ and the standard library.

```sh
sh experiments/intent-transfer/replications/catalog/replay.sh
```

To refit the original classifier separately, supply a directory containing the two pinned CLINC source files and a fresh output directory. The runner can fetch a hash-pinned source file if the cache lacks it. The recorded Python and library versions are in the provenance file.

```sh
study=experiments/intent-transfer
runner="$study/replications/registered/catalog-runner/catalog.py"
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 -B "$runner" simulate \
  --cache "$CLINC_CACHE" --reference "$study/out-of-scope" --out "$NEW_OUTPUT"
python3 -B "$runner" replay --out "$NEW_OUTPUT"
```

The full matrix retains all 150 unrounded scores on each of the 5,500 official test utterances. The decision ledger records one row per utterance, catalog and gate. Each row carries the three arm decisions, giving 33,000 directly paired rows. [Score vectors](all-scores.tsv.gz) · [Intent IDs](actions.tsv) · [Decisions](decisions.tsv.gz) · [All counts and rates](results.json) · [Source and runtime provenance](provenance.json) · [Output checksums](SHA256SUMS)
