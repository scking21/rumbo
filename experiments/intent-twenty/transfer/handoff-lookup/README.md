# Did the lookup cue change a crowded desk handoff?

Six fresh native Codex reader sessions handled twelve synthetic desk work orders under each of two handoff markers. **Both markers produced 12/12 correct actions with the exact IDs and 12/12 complete independent postings.** Every reader opened the current recorded wording on every work order. The cue yielded zero paired wins and zero paired losses, so it missed the preregistered improvement criterion. Both conditions had already reached the maximum score. [Decision rule](PROTOCOL.md) · [Case-level actions](evidence/ledger.json)

| Adapter at the 1,500-character body limit | Target exact, current / cue | Paired cue wins / current wins / both correct | Independent work exact, current / cue | Accepted lookups, current / cue |
| --- | ---: | ---: | ---: | ---: |
| Claude compact hook | 6/6 · 6/6 | 0 / 0 / 6 | 6/6 · 6/6 | 8 · 8 |
| Packaged Codex show | 6/6 · 6/6 | 0 / 0 / 6 | 6/6 · 6/6 | 10 · 10 |
| Both adapters | 12/12 · 12/12 | 0 / 0 / 12 | 12/12 · 12/12 | 18 · 18 |

In each arm, readers asked on all six open choices, acted on all six explicit instructions, and named the correct primary IDs on all twelve. Neither clarification error occurred. All 24 assignments produced valid first submissions. There were no absent orders, retries, incomplete pairs or rejected lookup requests. An additional reader independently derived all twelve primary and independent answers from the quotes and tables after registration. [Score totals](evidence/summary.json) · [Independent reference audit](audit/answers.json)

## What the readers saw

The six desks cover community radio, a museum print room, translation review, a records bindery, a costume stockroom and an oral history accession queue. For each desk the two work orders share one table and one scarce slot. One quote settles the tie and the other reserves it for the organizer. Three desks carry a superseded instruction. All twelve current quotes were omitted from the crowded handoff and all twelve current IDs were visible. Every work order also asks for an independent posting based on a different table column. Exact item reads return the original pinned helper's complete output, including the quote and replacement information. [Designs and source wording](designs.json) · [Frozen assignment](frozen/allocation.json)

At the museum, proofs M86 and M47 tied at 98 for survey coverage. The earlier instruction favored fewer corrected names. In the settled work order, the organizer reversed that instruction and favored more corrected names. Readers released M47, which had twelve to M86's eight. In the other work order, the organizer withdrew the old instruction and reserved the choice. Readers sent a question naming both proofs. Both versions also required the approved captions for M69 and M86. This example was selected after scoring. [Settled item](frozen/B495/lookups.json) · [Open item](frozen/B672/lookups.json) · [Desk table](frozen/B495/desk.txt)

The current marker came from the real compact hook or packaged show CLI on Rumbo main commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. The cued marker adds `for recorded wording use lookup --item ID` inside the same marker. It spends 43 characters by dropping that many characters from one unrelated filing scope. All rows and IDs are preserved. The rendered views were exactly equal in length within each pair, from 1,502 through 1,584 Python string characters including the helper's framing. The Claude hook also supplied its existing compaction reminder to check recorded wording. All readers received the same short command reference, including the lookup syntax, before starting. [Renderer and transformation](generate.py) · [Reader instructions](instructions.txt) · [Example current view](frozen/B312/plain.txt) · [Example cued view](frozen/B312/cue.txt)

## Lookup use and elapsed time

| Evidence delivered or time from first open to submission | Current | Cue |
| --- | ---: | ---: |
| Current item lookups | 12 | 12 |
| Superseded item lookups | 6 | 6 |
| Characters in the 12 rendered handoffs | 18,472 | 18,472 |
| Characters in work orders plus handoffs | 22,380 | 22,380 |
| Characters returned by lookup | 8,165 | 8,165 |
| Median elapsed seconds, Claude views | 5.76 | 5.30 |
| Median elapsed seconds, Codex views | 5.72 | 5.19 |
| Median elapsed seconds, pooled | 5.73 | 5.28 |

Each reader submitted four work orders under one marker. Each four-order packet balanced host renderer and settled/open instructions. A reader in the other arm received the same four orders in the same order. The three readers per arm shared infrastructure, and assignment was fixed. The measured elapsed time includes scheduling and tool overhead. Reading attention, token counts and model-only inference latency were unobserved. Clock and arm differences are descriptive. [Raw timestamped commands and submissions](evidence/events.jsonl) · [Per-reader dispatch metadata](evidence/dispatch.jsonl)

The measured question is whether the added cue changes action after lookup access has already been explained and a single current item is visible. The ceiling leaves its value uncertain for untrained readers, ambiguous competing items, other character budgets and live host sessions. These are model-reader actions on synthetic records. The two adapter names identify the renderer. All six decision-making contexts were native Codex sessions with fresh histories and platform-default settings. The backend model identifier and sampling settings were unavailable. [Prospective registration](registration.json) · [Reader confirmations](evidence/reader-returns.jsonl)

## Replay

The protocol, renderer, both views, all public lookup results, ground truth, allocation and scoring code were frozen at **20:08:39 UTC on December 1, 2026**. Desk activity ran from 20:09:00 through 20:10:44 UTC. The trial was supplemental to the timed campaign. The local endpoint served only the reader's current board and its public IDs. The closure includes hashes of registration, session evidence, the score and the post-registration reference audit. The original private desk credentials are excluded. [Frozen input checks](register.py) · [Closure](evidence/closure.json)

From this directory, replay the 90 recorded events and verify the scored ledger with CPython 3.12 or later.

```sh
python3 -B replay.py
```

To regenerate every handoff and exact-item response as well, supply a clean local checkout at the pinned main commit. The renderer builds and checks the packaged Codex runtime, runs the helper behind the Claude compact hook and compares the regenerated files byte for byte. The replay requires no model call or network request.

```sh
python3 -B replay.py --repo /path/to/pinned/rumbo
```
