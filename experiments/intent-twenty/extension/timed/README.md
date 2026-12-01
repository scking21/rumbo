# Twenty-worker extension, completed run

The extension produced **41,090,256 paired trials in 8,337 batches** through the capture at 2026-12-01T22:57:39.639939+00:00. The workers overlapped for **3,348.110 seconds**. The shortest credited time on a lane was **3,334.079 seconds**. The controller recorded normal completion and all 20 workers supplied matching closing receipts.

The common gate opened at 2026-12-01T22:01:42.982+00:00. Both duration targets were 3,325 seconds within the authorized December 1 window of 22:00–23:00 UTC (4–5 p.m. Central). Each lane generated seeded requests and evaluated two local policies against its fixed reference answer. The workers shared a host and used 3.187 process CPU-hours in total. Credited seconds exclude checkpoint writes.

This is attempt 2 at source revision `da0c66b88f6f742168fcf6a9705ef65639dd273d`. All 20 current seed ranges are disjoint from each other and the 20 ranges in the earlier run. Counts and duration on this page cover only the extension. Repeated public inputs are possible across different seeds. These measurements describe generator behavior and local CPU work. [Earlier run at its cutoff](https://github.com/scking21/rumbo/tree/55091d637c35af8e51b4e34d698e85014c8625bb/experiments/intent-twenty/results)

## Paired outcomes

Both policies matched the reference on 30,256,258 trials. Only the candidate matched on 8,849,866, only the baseline matched on 595,978, and both missed on 1,388,154. Lanes have different throughputs, so the table retains each comparison's own denominator.

| Lane | Paired trials | Baseline exact | Candidate exact | Baseline only | Candidate only | Credited seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01_units | 3,686,904 | 75.02% | 97.50% | 0 | 828,915 | 3,338.958 |
| 02_topk | 2,268,248 | 93.77% | 93.74% | 142,007 | 141,299 | 3,340.054 |
| 03_search | 1,725,176 | 60.63% | 87.97% | 0 | 471,694 | 3,340.745 |
| 04_alignment | 1,069,496 | 49.34% | 88.35% | 71,410 | 488,625 | 3,335.310 |
| 05_offers | 1,332,704 | 74.47% | 100.00% | 0 | 340,228 | 3,342.162 |
| 06_frequency | 1,431,640 | 69.75% | 92.85% | 0 | 330,718 | 3,341.989 |
| 07_dependencies | 2,050,392 | 93.76% | 96.13% | 79,389 | 127,872 | 3,340.135 |
| 08_rounding | 1,830,728 | 81.87% | 98.64% | 0 | 307,136 | 3,340.506 |
| 09_catalog_codes | 936,504 | 88.81% | 91.67% | 39,087 | 65,842 | 3,336.243 |
| 10_index | 2,668,072 | 100.00% | 100.00% | 0 | 0 | 3,340.189 |
| 11_budget | 1,735,584 | 67.35% | 100.00% | 0 | 566,634 | 3,340.371 |
| 12_redaction | 1,201,768 | 24.18% | 88.88% | 743 | 778,266 | 3,334.079 |
| 13_conditions | 3,255,464 | 81.42% | 93.13% | 1,761 | 382,892 | 3,339.981 |
| 14_allocation | 1,567,392 | 84.79% | 99.14% | 0 | 224,902 | 3,341.056 |
| 15_csv | 1,891,080 | 59.19% | 92.32% | 18,955 | 645,604 | 3,339.846 |
| 16_asof | 2,186,168 | 70.61% | 94.13% | 0 | 514,337 | 3,340.037 |
| 17_tradeoff | 2,675,976 | 92.82% | 100.00% | 0 | 192,079 | 3,340.174 |
| 18_versions | 1,914,160 | 50.57% | 95.03% | 16,980 | 868,060 | 3,340.510 |
| 19_facets | 2,030,816 | 72.23% | 88.89% | 225,646 | 564,050 | 3,340.192 |
| 20_changes | 3,631,984 | 67.54% | 95.37% | 0 | 1,010,713 | 3,339.399 |

## Verification

The audit verified all 8,337 linked batch records and their UTC and monotonic bounds. Its largest observed worker or checkpoint gap was 0.589 seconds, below the 12-second limit. Each worker committed an eight-second batch at a time. The frozen audit regenerated one predetermined full batch for each of the 20 lanes, covering 110,304 trials. All 337 archived examples were regenerated. The sampled canonical output digests and paired outcome counts matched. [Summary and replay selections](summary.json) · [Timing, counts and seed checks](verification.json) · [Raw compressed ledgers and receipts](ledger/) · [Checkpoint chain tips](anchor.json)

From this archive directory inside the repository checkout, run the following commands. The verifier uses the source and earlier summary pinned by SHA-256 in the extension packager.

```sh
sha256sum -c SHA256SUMS
python3 -B extension_archive.py verify . --replay
```
