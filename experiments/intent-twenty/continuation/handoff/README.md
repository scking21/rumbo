# Two-stage handoff compression

This study asks whether a short handoff preserves the requested edit when another assistant must act without the original conversation. The tasks are independently authored synthetic editing scenarios. Each job has two proposed edits, plus the option to ask for clarification.

The study uses four fresh summarizer desks and four different fresh decision desks. Two further decision desks receive options only. All desks run with no inherited conversation. The 32 source jobs consist of 16 deliberately matched pairs across two authors. The choices and reasons used for scoring are kept separate from prompts throughout collection.

## Files

- `PREREG.md` contains the pre-registered prompts, allocation rule, budget, scoring endpoint and analysis plan.
- `inputs/` contains the synthetic transcripts, editing options and original independently authored answer keys.
- `stage1/`, `stage2/` and `control/` contain the exact desk inputs, first-submission JSON responses and time-stamped SHA-256 seals. Summarizer prompts contain transcripts only. Decoder prompts show only anonymous job labels, handoffs and menus. Option-only control prompts omit the handoffs.
- `crosswalk.json`, `stage1_allocation.json` and `stage2/*.allocation.json` reconstruct source assignment, condition assignment, label maps and menu permutations. These crosswalks were not supplied to desk sessions.
- `metrics.json` and `rows.csv` provide aggregate and item-level scores. Text in these files is synthetic.

## Offline replay

Run from the directory containing this README with Python 3.9 or later. The standard library suffices.

```sh
python audit.py
python seal.py stage1
python seal.py stage2
python seal.py control
python score.py
```

The first command verifies blinded desk allocations. The next commands recompute SHA-256 against the original frozen prompts and raw responses. The last command calculates the metrics and item-level outcomes from the raw submissions. To recreate all prompt text in a **copy** of this directory, run `python prepare.py` and `python decode.py`, followed by the seal checks. Neither reconstruction script generates native model answers.

Reproducing the live collection requires fresh answerers. Give each desk only its one prompt file, through a transport-only instruction to submit the first response unedited. Complete the four stage-one desks, generate `stage2/*.prompt.txt` with `decode.py`, and deliver each to a different fresh desk. Two additional fresh desks receive one `control/*.prompt.txt` file each. Place each unaltered submission in its corresponding `*.raw.json` file. Keep author keys, labels and crosswalks hidden until all responses close.
