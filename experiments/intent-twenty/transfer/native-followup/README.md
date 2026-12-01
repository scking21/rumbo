# Masked native reading on two transfer sets

Four fresh Codex reader contexts answered all 46 independently authored proposal-board and recurrence cases correctly. Each case received one response from one context. The repaired software readers matched the same references on 17 of 22 proposal boards and 5 of 24 schedules. These counts describe the two fixed transfer sets. They measure reliability on this wording and these boards or calendars only.

| Held-out domain | Readers and cases | Valid responses | Native exact | Original software exact | Repaired software exact | Cases exact only for native versus repair |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| Proposal board | A 11, B 11 | 22/22 | 22/22 | Baseline 0/22, candidate 0/22 | 17/22 | 5 |
| Civil-date recurrence | A 12, B 12 | 24/24 | 24/24 | Flat 9/24, scoped 5/24 | 5/24 | 19 |

Every submission used the assigned key exactly once. There were no malformed or missing rows or foreign keys. Each of the 22 board references required one of three actions: 16 selections, 3 tie decisions, and 3 shortfall reports. Of the 24 recurrence references, 21 listed dates and 3 called for clarification. The descriptive pooled result was 46/46. Each domain had its own readers and sampled cases.

## Two observed cases

These two examples were selected after scoring. In `Q-5d3e523151d9`, the organizer requested the three most impactful submissions across all tracks, used earlier filing to break ties, and then asked for just the health IDs. The native answer selected only `P836`. In `Q-60bdd0793936`, the June 3 inspection moved to June 5 and later bookings retained their previous four-week cycle. The native answer listed June 5, July 1 and July 29. The repaired software missed both cases.

## What the comparison supports

The coordinator assigned four fresh contexts with the same neutral domain instructions. Readers received opaque keys and public inputs. Each context saw only its packet. The coordinator reports an independent context per packet and no prior exposure. The exact backend model identifier and sampling settings were unobserved. Each input has a single native observation. Shared infrastructure, the small synthetic samples and the fixed case mix limit conclusions about repeatability, wording outside the packets, deployment traffic and general model capability. Each software comparison uses the same case and reference as the native response. Software predictions came from the published follow-ups. Cross-domain differences also reflect the different original and repaired readers.

## Replay

From the checkout root, run `python experiments/intent-twenty/transfer/native-followup/replay.py`. The command reads the adjacent `topk-followup` and `recurrence-followup` directories, verifies commitments, reconstructs every masked packet from its public case projection, and independently checks every stored reference comparison. It prints SHA-256 digests for the regenerated summary and ledger and verifies both files byte for byte. No network, model call, third-party package or special working directory is required.

`PROTOCOL.md` specifies allocation, exact equality, coverage and failures. `registration.json` pins the protocol and pre-distribution files, and `closure.json` records the four sealed submissions. `comparators.json` pins the two existing case-level software prediction files used for the post-closure matched comparison. `summary.json` contains all counts. `ledger.jsonl` connects each reader response to its original source index, expected answer and software outcomes. `private/mapping.json` was withheld until returns closed and is included for reproduction. `SHA256SUMS` covers the published bundle.
