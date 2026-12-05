# Continuous dialogue-state measurements at close

The committed prefix contains **28,329 matched cases**, 169,974 view evaluations and **149,243 fresh model calls**. From 2026-12-02T12:08:46.149947+00:00 to 2026-12-02T17:48:45.199122+00:00, the observed span was 20,399.049 seconds. Monotonic work inside committed units totaled 20,322.757 seconds, including 20,125.160 seconds inside inference. Model process CPU totaled 20,044.024 seconds.

The slot-selected history produced 7,308 exact answers, 6,279 correct reviews and 6,664 reviews on settled values. Across all cases, positive gaps between units totaled 76.362 seconds, the longest gap was 0.251 seconds and the receipt chain recorded 0 worker identity changes.

| Evidence shown | Correct answer | Correct review | Unsupported answer on absent state | Wrong answer on settled state | Review on settled state | Mean token F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| current | 4,109 | 8,318 | 462 | 2,277 | 13,163 | 0.4596 |
| preceding | 5,203 | 7,584 | 1,196 | 2,811 | 11,535 | 0.4729 |
| recent | 7,463 | 6,120 | 2,660 | 5,619 | 6,467 | 0.5162 |
| user_only | 5,979 | 7,723 | 1,057 | 4,625 | 8,945 | 0.5161 |
| selected | 7,308 | 6,279 | 2,501 | 5,577 | 6,664 | 0.5157 |
| wrong_preceding | 4,164 | 7,782 | 998 | 3,097 | 12,288 | 0.4435 |

The order interleaves state-change strata from a public simulator. Adjacent turns in a dialogue are dependent. Exact agreement uses accepted normalized strings and can miss paraphrases. An unsupported answer assigns a concrete value when the slot is absent or cleared. A review means the reader abstained. The timing includes completed units only. The closing fresh-model replay has a separate receipt.

[Cumulative scores and per-stratum counts](summary.json) · [Checkpoint manifest](manifest.json) · [Closing verification procedure](../../CLOSING_REPLAY.md)
