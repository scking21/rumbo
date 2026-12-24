# Which roster did the user mean?

The sheet on the desk listed Ada and Ben when the user requested a proof. At dispatch, the desk corrected its historical record to Ada and Eli. “Use the names on the roster at the time of this request” yields Ada and Eli. Adding “as printed” yields Ada and Ben. All three readers saw the same reports and instruction. The reader that distinguished the effective date of membership from the publication date of a report recovered **34 of 36** held-out decisions. The reader that kept the snapshot available at the indicated stage got **27**, and dispatch-time roster expansion got **16**. [Challenge records](challenge.json) · [Manual reference](challenge-key.json)

| Challenge outcome | Live | Frozen at indicated stage | Reconciled history |
|---|---:|---:|---:|
| Exact decisions / 36 | 16 | 27 | 34 |
| Both sides exact / 18 pairs | 5 | 9 | 16 |
| Exact nonempty recipient sets / 27 | 11 | 21 | 25 |
| Returned unknown on a determinate case / 30 | 1 | 4 | 2 |
| Returned a delivery on an unresolved case / 6 | 3 | 1 | 0 |
| Returned a delivery when none was due / 3 | 1 | 1 | 0 |
| Included an explicitly excluded person / 19 cases with known exclusions | 0 | 2 | 0 |
| Extra / missing recipients across the 27 nonempty sets | 16 / 20 | 3 / 9 | 0 / 4 |

The frozen reader could use the expressly named closing list and accumulate contributions from people who had left. Its seven additional errors against the reconciled reader all involved later evidence about an earlier stage. Two would have delivered to an expressly excluded auditor, Ori in M06b and Tom in M18b. That is two distinct case-person errors. When the live reader also proposed a delivery in M18b, it picked Uli, who joined after closing. That counts as an erroneous delivery on an empty eligible set. Uli had no explicit exclusion. All predictions and denominators are available for inspection. [Per-case results](results.json) · [Scoring code](evaluate.py)

Both reconciled misses were false abstentions. In M15b the parser missed the contribution wording “put pen to paper.” In M16b it missed the closure wording “when sign-ups wrap up.” The six genuinely unresolved decisions covered missing records, an ambiguous plural reference and changing membership with no specified cutoff. One cancellation and two empty eligible audiences called for no delivery. In the two-case development pair, the frozen and reconciled readers each got both sides right. The live reader missed both. [Pilot](pilot.json) · [Reference](pilot-key.json)

The same investigator wrote the deterministic readers, synthetic records and manual labels. Each pair shares a desk log and varies the instruction or appends one report. Desk rows identify their group, effective stage and publication stage, and each row reports a complete set. The benchmark assumes unique names and an authoritative desk for each group. Real workflows must establish those facts, tie a correction to the right snapshot, and interpret the user's timing and exceptions. The bare-list convention here requires agreement across all three stages. The idiom failures show the limits of this English parser. The 36 cases measure these designed contrasts and do not estimate real-user accuracy. No models, real recipients, external services, or Rumbo installation are involved. [Pre-challenge protocol](PROTOCOL.md) · [Reader implementation](model.py)

## Replay

Run from this directory with Python 3.8 or later and its standard library. The checksum commands use GNU coreutils. The first manifest was written before composing the challenge, the second before the first scored run. Each prediction receives only its instruction and visible reports.

```sh
sha256sum -c freeze.sha256
sha256sum -c challenge.sha256
PYTHONDONTWRITEBYTECODE=1 python3 evaluate.py --out /tmp/rumbo-membership.json
cmp results.json /tmp/rumbo-membership.json
PYTHONDONTWRITEBYTECODE=1 python3 evaluate.py --split pilot --out /tmp/rumbo-membership-pilot.json
```
