# Generated rendering results

Passed 46,257 distinct seeded records in 586 batches. The sum of successful batch durations was 4.001 hours, measured at process boundaries. Each passing record was rendered three times. The checkpoint file retains any failures, including their seed. These are deterministic output checks; model readers were evaluated separately.

First batch started at 2026-12-01T02:55:14+00:00. Last batch finished at 2026-12-01T06:55:28.160+00:00. Times in the checkpoint log are UTC. Batches ran sequentially. The first seed was 100000 and the last was 146256.

| Phase | Entry point | Passed records | Wide records | Complete views | Evidence omitted | Status region shortened | Failed batches |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| start | Source record CLI | 720 | unmeasured | 233 | 300 | 187 | 0 |
| revised | Packaged Codex helper | 240 | 32 | 71 | 106 | 63 | 0 |
| revised | Source record CLI | 160 | 22 | 39 | 89 | 32 | 0 |
| final | Source record CLI | 1,440 | 176 | 414 | 672 | 354 | 0 |
| final | Packaged Codex helper | 1,360 | 160 | 379 | 642 | 339 | 0 |
| endpoints | Packaged Codex helper | 21,205 | 2739 | 6253 | 9831 | 5121 | 0 |
| endpoints | Source record CLI | 21,132 | 2624 | 6099 | 9854 | 5179 | 0 |

The start phase used the existing PR renderer at `90f267d`. The revised and final phases used the renderer in `1370ccd`. The final harness added a stricter check for clipped decision rows and quote packing at that same revision. The endpoints phase tested `271c35d`, which alternates recent and early active choices within each status. It can be replayed with the committed harness, the recorded first seed and batch size. Earlier harness iterations are identified by their SHA-256 fingerprints. Each phase used disjoint seeds. Counts across adapters reflect separate inputs; the independent parity check used identical inputs.

Full suite results on the revised checkout were 530 repository tests with 33 optional skips and 596 adapter tests with one optional skip. Both suites completed successfully. The packaged Codex and canonical helper also produced identical output at 16 limits for a fixed 38-item record.

[Batch checkpoints](soak-batches.jsonl) · [Model experiments, failure cases and reproduction commands](README.md)
