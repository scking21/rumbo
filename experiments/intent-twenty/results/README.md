# Twenty-lane results at the user-directed cutoff

The 20 workers recorded **116,705,776 paired trials in 6,720 complete batches**. Their shared interval was **8,410.201 seconds**. The least credited time for any lane was **8,400.963 seconds**. The registered target required both measures to reach 10,800 seconds. The run ended early at the user’s request.

The shared gate opened at 2026-12-01T19:34:23.481+00:00. The operator requested closure at 2026-12-01T21:54:30.004+00:00 and observed all workers gone at 2026-12-01T21:54:38.333+00:00. The hard session deadline was 2026-12-01T22:00:00+00:00. The archived batches used 9.019 CPU-hours in total. The controller recorded `interrupted`. The shared interval measures elapsed time from the last lane’s first batch start to the first lane’s final batch end. Credited seconds exclude checkpoint overhead. Only committed batches contribute to these figures. [Configuration](ledger/config.json) · [Operator closure](closure.json) · [Controller stop](ledger/stop.json) · [Controller finish](ledger/finished.json)

## Decisions by experiment

Both policies received the same generated case and were compared with the lane’s fixed reference. Related inputs can recur across seeds. The rates describe local policies on each case generator. The timed path included case generation, both policies, reference scoring and logging. Transfer to independently written requests was measured separately. [Study design](../EXPERIMENTS.md) · [Reference-answer review](../quality/README.md) · [Blind transfer study](../transfer/README.md)

| Lane | Paired trials | Baseline exact | Candidate exact | Baseline-only | Candidate-only | Credited seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [01_units](../lanes/01_units/README.md) | 10,906,640 | 75.00% | 97.51% | 0 | 2,454,243 | 8,400.963 |
| [02_topk](../lanes/02_topk/README.md) | 6,860,304 | 93.76% | 93.74% | 429,261 | 428,333 | 8,402.099 |
| [03_search](../lanes/03_search/README.md) | 4,727,496 | 60.60% | 87.99% | 0 | 1,294,885 | 8,402.564 |
| [04_alignment](../lanes/04_alignment/README.md) | 3,168,856 | 49.32% | 88.35% | 210,878 | 1,447,673 | 8,404.281 |
| [05_offers](../lanes/05_offers/README.md) | 3,916,536 | 74.46% | 100.00% | 0 | 1,000,298 | 8,403.609 |
| [06_frequency](../lanes/06_frequency/README.md) | 3,908,864 | 69.77% | 92.87% | 0 | 902,854 | 8,402.778 |
| [07_dependencies](../lanes/07_dependencies/README.md) | 6,099,176 | 93.75% | 96.16% | 233,939 | 381,414 | 8,402.168 |
| [08_rounding](../lanes/08_rounding/README.md) | 5,083,488 | 81.85% | 98.63% | 0 | 852,956 | 8,402.856 |
| [09_catalog_codes](../lanes/09_catalog_codes/README.md) | 2,811,416 | 88.81% | 91.67% | 117,343 | 197,595 | 8,404.236 |
| [10_index](../lanes/10_index/README.md) | 7,385,896 | 100.00% | 100.00% | 0 | 0 | 8,401.999 |
| [11_budget](../lanes/11_budget/README.md) | 4,863,360 | 67.35% | 100.00% | 0 | 1,587,781 | 8,402.894 |
| [12_redaction](../lanes/12_redaction/README.md) | 3,633,016 | 24.26% | 88.92% | 2,186 | 2,351,265 | 8,403.935 |
| [13_conditions](../lanes/13_conditions/README.md) | 8,706,072 | 81.40% | 93.12% | 4,609 | 1,024,734 | 8,401.729 |
| [14_allocation](../lanes/14_allocation/README.md) | 4,584,032 | 84.80% | 99.16% | 0 | 658,243 | 8,402.460 |
| [15_csv](../lanes/15_csv/README.md) | 5,287,664 | 59.08% | 92.34% | 53,076 | 1,811,654 | 8,402.529 |
| [16_asof](../lanes/16_asof/README.md) | 5,957,976 | 70.58% | 94.11% | 0 | 1,402,269 | 8,401.621 |
| [17_tradeoff](../lanes/17_tradeoff/README.md) | 7,943,208 | 92.86% | 100.00% | 0 | 567,456 | 8,401.814 |
| [18_versions](../lanes/18_versions/README.md) | 5,329,072 | 50.52% | 95.00% | 47,715 | 2,418,180 | 8,402.574 |
| [19_facets](../lanes/19_facets/README.md) | 5,720,752 | 72.23% | 88.89% | 635,639 | 1,588,855 | 8,401.951 |
| [20_changes](../lanes/20_changes/README.md) | 9,811,952 | 67.53% | 95.35% | 0 | 2,729,631 | 8,401.460 |

## Evidence and replay

The frozen audit verified 20 complete prefix chains and their contiguous seed ranges. All 6,720 recorded batch intervals passed the UTC and monotonic bounds. The archive contains 20 matching per-worker closing receipts. The largest within-step or checkpoint gap was 0.736 seconds. The configured maximum was 12 seconds. [Timing and receipt checks](verification.json) · [Post-closure host clocks](archive-clock.json) · [Published prefix anchors](anchors/)

The independent audit regenerated the predetermined full batch for each of the 20 final ledgers, 377,200 cases in total. It also regenerated all 337 archived examples. Each sampled digest and its paired outcome counts matched the stored batch. [Sample results](summary.json)

The experiment source was `da0c66b88f6f742168fcf6a9705ef65639dd273d`. To verify this archive and reproduce its recorded sample selection, run the commands from the repository root. [Machine-readable summary](summary.json) · [File hashes](SHA256SUMS) · [Frozen source hashes](SOURCE_SHA256SUMS)

```sh
(cd experiments/intent-twenty/results && sha256sum -c SHA256SUMS)
python3 -B experiments/intent-twenty/results/cutoff_package.py verify experiments/intent-twenty/results --replay
```

The original final-length sample selection can also be run directly.

```sh
python3 -B experiments/intent-twenty/audit.py experiments/intent-twenty/results/ledger --live --replay
```
