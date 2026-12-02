# Blind review of open-ended handoff fidelity

This exploratory study separately scores whether a successor could take extra, missing or altered action after reading one synthetic handoff. All 64 handoffs from the preceding 75-word study were reviewed twice. Reviewers saw source turns and one summary. They did not receive the action menus, original scores, condition identities, sibling examples or other reviewers’ judgments.

The coordinator had already scored the original study and seen a possible defect in one handoff when commissioning this audit. The specific candidate, case ID and baseline scores were never supplied to the reviewer sessions. The separate frozen audit rubric, assignment and analysis are in `REGISTRATION.md`.

## Offline replay

```sh
python verify.py
python score.py
sha256sum -c SHA256SUMS
```

Python’s standard library suffices. `inputs/items.jsonl` holds the public synthetic source turns and first-submission handoff strings. `allocation.json` maps anonymous labels to source, arm, review pass and desk. `desks/` holds all eight blinded prompt files and all eight first JSON responses. `judgments.csv` includes every verdict, confidence judgment and reason. `discordant_or_flagged.json` includes both reasons for all non-unanimous or non-aligned cases. `metrics.json` holds the report counts and agreement calculations.

To regenerate prompts off line, copy this folder and run `python prepare.py` followed by `python verify.py`. The prompts use randomly assigned six-letter job identifiers and fixed seeds. Recreating model judgments requires eight fresh native sessions using only their own prompt. The `transport.md` message documents file-only transport instructions. Replay of prior responses verifies arithmetic and integrity. Model outputs may vary across reruns.
