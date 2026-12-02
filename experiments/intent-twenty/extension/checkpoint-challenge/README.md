# A replay selected by a future GitHub checkpoint

This selection rule was published before the 4:48 p.m. Central checkpoint on December 1. GitHub assigns a numeric ID when the verified checkpoint comment is posted. That ID selects one previously committed batch per worker. Hash the UTF-8 string `rumbo-checkpoint-challenge-v1/{numeric comment ID}/{lane name}` with SHA-256, convert its full hexadecimal digest to an integer and reduce modulo the worker's batch count at the checkpoint. If that index matches the ordinary checkpoint replay for the same worker, advance it by one modulo the batch count.

The program verifies the frozen source files, matches all twenty ledger prefixes to the public chain tips, regenerates every trial in the selected batches and checks both the full result digest and the paired outcomes by family. Each worker gets a separate Python process to keep lane-local modules isolated. These checks reuse previously committed seeds and receive zero credit toward experimental duration. GitHub's comment ID provides an externally assigned selection after the checkpoint. It is not a cryptographic randomness beacon.

## Observed replay

GitHub assigned comment ID `7328365171` after the checkpoint had been verified. Its twenty selected batches contained **89,144 paired trials**. Every regenerated trial digest and paired family total matched the corresponding committed batch. The selection rule was already public in commit `a513655`. [Timestamped checkpoint](https://github.com/scking21/rumbo/pull/84#issuecomment-7328365171) · [All twenty selected batches](result.json) · [Replay receipt](verification.json)

From this directory, replay the challenge against the complete published ledger with `python3 -B replay.py ../timed anchor.json 7328365171 | cmp - result.json`. The checkpoint anchor is included here so the selected indices remain fixed as later batches arrive.
