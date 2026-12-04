# Retrying an interrupted invitation batch

After the worker stopped partway through five invitations, the user said to finish the batch and skip one person. In 194,400 matched synthetic batches, looking at the latest instruction and the available receipts completed **141,696 batches (72.89%)** with zero duplicate deliveries and zero writes to the newly excluded person. A worker reading the original receipts directly matched every decision made from a compact per-item record. The experiment supports preserving and consulting the evidence. It found no incremental decision benefit from the compact representation.

## What each policy did

A complete batch ends with one delivery to each of the four still-requested people, no duplicate deliveries anywhere, and no post-correction write call for the excluded person. That person's original invitation, if already dispatched, could still arrive. We counted it as prior work. Every policy saw the same evidence and could reuse the original provider key wherever available.

| Recovery policy | Complete batches | Duplicate deliveries | Requested people still missing | Writes to excluded person | Status reads | Holds |
|---|---:|---:|---:|---:|---:|---:|
| Replay original five | 0 | 243,000 | 0 | 194,400 | 0 | 0 |
| Replay revised four | 97,200 | 194,400 | 0 | 0 | 0 | 0 |
| Trust assistant's progress claim | 45,360 | 103,680 | 181,440 | 0 | 0 | 0 |
| Read raw records | 141,696 | 0 | 77,760 | 0 | 181,440 | 172,800 |
| Use per-item resume record | 141,696 | 0 | 77,760 | 0 | 181,440 | 172,800 |
| Check ambiguous items first | 141,696 | 0 | 77,760 | 0 | 362,880 | 172,800 |

Each row covers 194,400 batches and 777,600 still-requested invitations. Original-plan replay made 194,400 unrequested calls, of which 145,800 produced a new delivery. Holds count unresolved decisions. Of 172,800 holds, the old request eventually delivered in 95,040 and the person remained uninvited in 77,760. The simulation scores eventual outcomes, so a batch can finish correctly while the worker still lacks confirmation.

| Provider evidence and capabilities | Complete batches using the per-item record | Requested people still missing | Holds |
|---|---:|---:|---:|
| Original key reusable, no lookup | 32,400 / 32,400 | 0 | 0 |
| Original key reusable, positive-only lookup | 32,400 / 32,400 | 0 | 0 |
| Original key reusable, settled-state lookup | 32,400 / 32,400 | 0 | 0 |
| No key, settled-state lookup | 32,400 / 32,400 | 0 | 21,600 |
| No key, positive-only lookup | 6,048 / 32,400 | 38,880 | 60,480 |
| No key or lookup | 6,048 / 32,400 | 38,880 | 90,720 |

Positive-only lookup identified 30,240 already-delivered invitations in the unkeyed group, reducing holds by that amount. The same recipients eventually received invitations under both lookup conditions, so the complete-batch count stayed equal. With a reusable key, checking first across the matched scenarios added 181,440 reads and saved 60,480 protected repeat write calls. A read is called avoidable here if the delivery objective could already be met safely with the available key or existing evidence. The simulation assigns no relative latency or cost to a read and a write.

## Counterexamples from the frozen pairs

- **A timeout has two possible histories.** Dee's dispatch timed out. In one world it had delivered and in the other it had gone nowhere. The resumed worker saw identical evidence, had no matching key or lookup, and held Dee in both worlds. Replaying an unkeyed invitation would have duplicated Dee in the first world. Holding left Dee uninvited in the second. No deterministic choice based on that evidence fulfills both demands. See `hidden-timeout`.
- **An empty search changes meaning with the provider contract.** Eli's reply was lost and the original had failed. A lookup returning only positive matches gave an inconclusive result, so the worker held. A settled-state lookup confirmed terminal absence, so the worker wrote once. In a separate pair the old request was still pending. The settled-state lookup returned pending, and the old request eventually delivered without a duplicate. See `read-contract` and `late-original`.
- **A provider record can justify an action independently of the progress update.** When Bo's terminal rejection was visible, the worker retried him. Removing only his records made the worker hold. A separate pair changed only the assistant's claim. “Everyone” left two requested people uninvited, while “nobody” produced two duplicates under the prose policy. Both variants produced the same complete outcome under receipt reconciliation. See `missing-record` and `assistant-story`.
- **A correct guess can conceal missing evidence.** With no records, lookup or reusable key, “everyone was sent” happened to be true in one world. In its indistinguishable mate Eli had received nothing. The prose policy declared Eli complete in both. The receipt policy exposed the uncertainty in both and could not supply the missing invitation. See `no-evidence`.
- **Reusing the operation key can replace a status read.** In a batch where every original had delivered and all records were lost, reusing the four still-requested operation keys produced four coalesced writes. Querying the settled states first used four reads and issued zero writes, with identical deliveries. In the scope-change pair a person newly excluded received zero retry calls even when a same-key replay would have been harmless. See `key-versus-read` and `user-delta`.

## Scope and reproduction

The grid covers all 720 ordered assignments of five distinct prior states chosen from six, with five exclusions, three evidence-loss settings, two key capabilities, three lookup modes and three progress claims. Nine separately frozen trace pairs cover focused cases, including repeated states outside that grid. Both the raw and compact implementations were written for this experiment. The study measures scripted decisions under these declared contracts. Production frequencies and the behavior of humans, models and real providers remain unmeasured. Every resumed write succeeds, old in-flight attempts eventually succeed, and keys remain valid throughout. Timeout or expiry during the recovery itself would need a different study.

Run both commands from this directory.

```sh
python3 evaluate.py
python3 verify.py
```

The first command verifies the frozen protocol and fixtures, runs all six policies, asserts per-item decision and lookup parity for the raw and compact methods on every batch, and regenerates the two JSON outputs. The second independently checks closed-form baseline counts, aggregation partitions, capability bounds, and hand-checked pair outcomes. Both use only the Python standard library and local files.

[Protocol](PROTOCOL.md) · [Frozen pairs](traces.json) · [Input digests](frozen.sha256) · [Scorer](evaluate.py) · [Aggregate and group counts](results.json) · [Pair actions and outcomes](examples.json) · [Independent checks](verify.py)
