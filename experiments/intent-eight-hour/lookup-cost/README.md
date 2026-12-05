# Checking a complete quote added about 11 microseconds to warm rendering

The frozen PR #86 candidate took **10.88 µs more per complete quote** than its pointer-only control after accounting for the shipped renderer on the same record and question. The 95% record-bootstrap interval was **5.68 to 14.68 µs**. A fresh driver repeated the entire schedule and measured **11.08 µs** with an interval of **6.49 to 14.47 µs**. CPU estimates for the same contrast were 10.89 and 11.07 µs. This measures rendering a complete evidence row, including the candidate's bookkeeping and check for a relation warning. [Registered protocol](PROTOCOL.md) · [Repeat registration](repeat-registration.json) · [First estimates](evidence/summary.json) · [Repeat estimates](evidence/repeat/summary.json)

The same 48 questions from 24 records produced 48 one-quote displays, 48 pointer-only displays and 48 four-quote displays in each revision. **All 144 bank displays were byte-identical.** At four displayed quotes the candidate added 38.95 µs and 44.02 µs per warm rendering. On seven public development cases where the rule genuinely fired, all seven displayed exactly one warning, adding 76–87 characters and 22.79 µs or 24.59 µs of warm rendering time in the two runs. Removing the optional `review` field recovered the original parsed rows in every condition. Both arms kept their budget and returned the expected status and complete wording or the actual `--item` pointer. [Exact stdout and output shapes](evidence/displays.jsonl.gz) · [Prior public warning outcomes](../product/benchmark/README.md)

Starting from a fresh interpreter made the complete CLI much slower and its paired differences noisier. For a single silent quote, the candidate took 4.62 ms longer in the first run and 6.13 ms longer in the repeat. The repeat interval included zero. Even pointer-only invocations added 7.30 and 11.35 ms. In the initialized renderer the corresponding pointer differences were 0.13 and 0.06 µs, with both intervals spanning zero. The isolated process-start-and-module-load comparisons also had intervals spanning zero. The cold full-quote-minus-pointer contrasts were −1.32 ms [−4.06, +5.55] and −8.69 ms [−11.97, −4.45]. Fresh command timings cannot localize the microsecond cost of checking a quote. [Complete paired timings](evidence/pairs.jsonl.gz) · [Repeat timings](evidence/repeat/pairs.jsonl.gz)

## Latency by entry point

The two middle columns give the first run's per-arm median and p95. The final columns show the median paired candidate-minus-shipped difference with its 95% percentile interval. The paired analysis takes medians across repetitions, questions within each record, and then records. Each arm went first equally often within every question, condition and phase. Warm quantiles describe per-call means within a batch of 32 handler calls or 96 renderer calls. The source tables include both runs' wall and CPU quantiles, relative changes and results by first arm. [First run](evidence/summary.json) · [Repeat](evidence/repeat/summary.json)

| Entry point and unit | Display | Shipped p50 / p95 | Candidate p50 / p95 | First paired difference [95%] | Repeat paired difference [95%] |
|---|---|---:|---:|---:|---:|
| Fresh initialization (ms) | Module load | 130.63 / 201.32 | 135.59 / 209.28 | +0.91 [−1.99, +4.71] | +3.60 [−6.89, +9.09] |
| Fresh CLI (ms) | Pointer only | 122.78 / 200.59 | 128.88 / 200.89 | +7.30 [+4.78, +9.65] | +11.35 [+7.13, +19.12] |
| Fresh CLI (ms) | One quote | 125.07 / 205.24 | 129.31 / 204.27 | +4.62 [+2.57, +7.19] | +6.13 [−1.18, +10.18] |
| Fresh CLI (ms) | Four quotes | 123.09 / 190.58 | 129.14 / 218.24 | +9.91 [+7.55, +11.82] | +4.61 [−2.52, +11.79] |
| Fresh CLI (ms) | One quote, warning | 134.61 / 230.73 | 130.89 / 194.63 | −0.89 [−8.24, +13.93] | +2.62 [−18.39, +12.30] |
| Warm lookup handler (µs) | Pointer only | 51.15 / 109.45 | 50.79 / 113.29 | +0.10 [−1.26, +1.58] | +0.81 [+0.01, +2.30] |
| Warm lookup handler (µs) | One quote | 53.88 / 104.75 | 70.03 / 142.36 | +18.15 [+11.11, +20.51] | +14.63 [+8.14, +20.10] |
| Warm lookup handler (µs) | Four quotes | 116.68 / 238.12 | 171.73 / 357.35 | +45.25 [+25.70, +64.62] | +51.03 [+33.01, +71.31] |
| Warm lookup handler (µs) | One quote, warning | 59.07 / 88.15 | 93.29 / 164.39 | +34.55 [+26.40, +45.49] | +34.37 [+23.26, +55.44] |
| Warm renderer (µs) | Pointer only | 5.35 / 10.33 | 5.47 / 10.85 | +0.13 [−0.06, +0.19] | +0.06 [−0.17, +0.11] |
| Warm renderer (µs) | One quote | 6.01 / 11.47 | 19.33 / 40.08 | +10.83 [+5.63, +14.89] | +11.13 [+6.50, +14.59] |
| Warm renderer (µs) | Four quotes | 31.83 / 63.94 | 83.59 / 171.59 | +38.95 [+20.28, +55.63] | +44.02 [+28.80, +54.90] |
| Warm renderer (µs) | One quote, warning | 5.85 / 11.30 | 30.25 / 78.21 | +22.79 [+17.91, +42.63] | +24.59 [+17.77, +34.52] |

The warm handler reread, validated and ranked the actual record with pre-parsed arguments. Its quote-minus-pointer difference was 17.96 µs [10.80, 22.45] and 15.30 µs [7.40, 17.87]. With a single silent quote, paired warm-handler increases were 32.2% and 29.2%. The baseline work is small enough that these relative changes correspond to tens of microseconds. Case order affected some estimates. For example, the first run's cold four-quote cost was 17.42 ms with shipped first and 5.73 ms with candidate first. [Order-stratified estimates](evidence/summary.json)

## Measured execution

The first run lasted 212.09 seconds from 11:03:42 through 11:07:14 UTC on December 2, 2026. The repeat lasted 217.59 seconds from 11:07:18 through 11:10:55 UTC. The table counts directly timed invocations across both arms in **each** run. Warmup, staging, output checks and analysis are outside the phase totals. The warm renderer used the actual arm-specific ranking once prepared. The fresh initialization probe started Python and evaluated the whole pinned module through `runpy` without dispatching a command. The normal CLI used a distinct child for each invocation and could reuse the machine's OS page cache. [First run receipt](evidence/receipt.json) · [Repeat receipt](evidence/repeat/receipt.json)

| Phase | Paired batches per run | Timed invocations per run | First wall / CPU seconds | Repeat wall / CPU seconds |
|---|---:|---:|---:|---:|
| Fresh initialization | 96 | 192 | 28.09 / 27.82 | 28.30 / 28.05 |
| Fresh CLI | 604 | 1,208 | 169.29 / 167.70 | 174.19 / 171.39 |
| Warm lookup handler | 1,208 | 77,312 | 7.64 / 7.59 | 7.71 / 7.65 |
| Warm renderer | 1,208 | 231,936 | 6.32 / 6.26 | 6.52 / 6.37 |
| Total | 3,116 | 310,648 | 211.34 / 209.37 | 216.72 / 213.46 |

Both runs used CPython 3.12.14 on the same shared Linux host. Five CPUs were visible with a four-core cgroup quota. One-minute load rose from 0.13 to 2.43 during the first run and ended the repeat at 2.04. A separate two-thread ONNX inference workload started on the host around 11:05–11:06 UTC. Each benchmark ran its arms sequentially in balanced randomized order, retained scheduling outliers and measured child or process CPU separately from elapsed time. The initialization interval resamples 24 scheduling labels whose observations are dispersed through the run. The lookup intervals resample 24 designed record groups or seven prior positive controls. A repeat on this host measures a second time window. It supplies no estimate of across-host, user-facing or production-tail variation.

## Offline replay

Use Linux, Git and Python 3.12. Run the commands from this directory in a clone containing shipped commit `38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a`. The driver verifies the shipped and candidate source SHA-256 values. If candidate commit `fbe37eb821f1b5be944548f9ade056c4cfa24141` is absent, the driver reconstructs its identical runtime from the bundled patch. Supply a fresh output directory to each run.

```sh
python3 -B audit.py evidence
python3 -B audit.py evidence/repeat
PYTHONHASHSEED=0 python3 -B bench.py replay --out /tmp/rumbo-cost-replay
PYTHONHASHSEED=0 python3 -B bench.py measure --out /tmp/rumbo-cost-measure
python3 -B analyze.py /tmp/rumbo-cost-measure/pairs.jsonl.gz
```

Both archived audits rebuilt every aggregate from the paired timings, checked the first-arm balance, compared 220 prior source and packaged CLI returns, and matched the original pressure generator's 144 record byte digests. The independent display replay checked all 3,116 archived schedule positions and ran 302 fresh CLI invocations across the 151 fixtures in 42.02 seconds. Every predicted stdout, stderr and exit status matched. Identical outputs, inputs and aggregate calculations are replay targets. New measurements reflect the new machine and its workload. [First audit](evidence/audit.json) · [Repeat audit](evidence/repeat/audit.json) · [Fresh CLI replay](evidence/fresh-cli-replay.json)
