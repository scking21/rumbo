# Verifying the time and cases independently

GitHub received the live checkpoint at 5:55:16 p.m. Central. The complete batches ending by 5:55:00 p.m. cover 12,840,960 paired simulated decisions. They span 714.568 seconds from the first batch to the last, including 526.052 seconds executing batches and 512.793 seconds of process CPU. [GitHub timestamp and chain tip](https://github.com/scking21/rumbo/pull/84#issuecomment-7329928546) · [Machine-readable checkpoint](checkpoint.json)

The externally assigned comment ID, 7329928546, selects a batch from each of twelve chronological groups of the final batch ledger. The selection rule was published in advance. The verifier recomputes the entire hash chain, checks the halfway checkpoint against its timestamp boundary, compares the terminal hash with the closure, and regenerates every stored outcome for the selected batches. The retained early archive manifest records three complete shards checked before the midpoint. [Published selection rule](../STRESS-REPLAY.md) · [Original early archives](prefix-archive.json)

From this directory after final publication, run the following commands.

```sh
python3 -B replay.py ../temporal-state checkpoint.json comment.json > /tmp/rumbo-twelve-strata.json
cmp /tmp/rumbo-twelve-strata.json results.json
```

This verifies a sample of the deterministic generator plus the recorded chain. The final temporal study provides the full raw data and a separate verifier for all stored outcome bytes. The thread's native reader studies have their own first-response files.
