# Masked live reader comparison

This directory contains a matched comparison of two instructions for handling operational handoffs. Eight fresh native readers each handled six items. For each item the first accepted disposition fixes the primary operation or focused question and the independent secondary action. The lookup command reads the assigned case's named local record and logs the access.

## Replay

With Python 3.10 or later, run the following from this directory.

```sh
python program/replay.py
```

Replay verifies the sealed files, scores the preserved first decisions using the frozen inputs and reference, and compares every resulting score file byte for byte with the delivered outputs. It requires no network access or model calls.

## Files

- `registration/` holds both prompts, the common desk instructions, the counterbalanced assignments and scoring protocol.
- `input/` holds the unchanged public case briefings, source records and block assignments.
- `desks/` holds each reader's prompt, ordered queue and append-only command log. Each accepted submission contains its original typed decision.
- `receipts/` holds the registration digest, launch identities, prediction closure and bundle checksums.
- `reference/gold.json` contains the independent key opened after the prediction closure.
- `output/decisions.csv` gives each first disposition, selected public option parameters, independent action, and item-level endpoints. `lookups.csv` gives actual opened and failed record requests in desk order. `sensitivity.csv` gives the prespecified 16 effort weightings. `scores.json` contains paired outcomes and marginal totals.

Reader isolation used fresh session history, limited desk commands and explicit masking instructions. The shared filesystem provided logical isolation. Each desk made simulated operational decisions using genuine local read-only source retrieval. Option selection binds the action to the exact payload in the public case. The tool only wrote experiment receipts.

[RESULT.md](RESULT.md) contains the primary results, effort comparison, example trace and limits. The earlier program digest in `receipts/program_predata.sha256` predates the frozen source-grounding diagnostic. `receipts/program_final_predata.sha256` identifies the scored program. The author's original holdout manifest records the upstream source layout.
