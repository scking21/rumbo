# Experiment 09 · Resolving a catalog model from a transcription

A customer wants the exact label-printer **model and revision**. A scanner reading is exact. A handwritten reading may have one insertion, deletion, substitution or adjacent swap. The customer can offer two alternate readings, a roll width, a port description, a revision tag or an inspection seal. The intake rule asks for clarification when zero or multiple catalog entries fit.

Each seed supplies a seven-row synthetic catalog containing several near-colliding numbers and two revisions with an identical model code. Twelve equally sampled families vary evidence reliability, spelling, combinations of clues, alternate readings, contradictions and unfamiliar language. Catalog order, attributes, readings and descriptions vary. A label or model value may recur across seeds.

Both policies receive the same catalog and customer text, parse the same clues and enforce the same edit budget. The baseline filters by every recognized feature, computes optimal-string-alignment distance and selects a unique nearest match. The candidate identifies a row only when it is unique among **all** rows within the allowed transcription error. The answer key uses the structured source report, independently checks each one-step character operation and enumerates all rows consistent with the customer's evidence. The intended source printer alone cannot determine the gold answer when its neighbors also fit.

## Development check

Run `python dev_check.py` from this directory. Over seeds 0–1199, exact action/model/revision agreement was 1,060/1,200 (88.3%) for the baseline and 1,100/1,200 (91.7%) for the candidate. Of 404 reports requiring clarification, nearest-match ranking made 84 unwarranted identifications. The candidate avoided all 84. Across the complete sweep, the baseline made 140 incorrect identifications. The candidate missed 100 resolvable cases by seeking clarification.

Six hand-authored reports use a separate three-row catalog. The baseline got four right and the candidate five. For the handwritten reading “ZY 4183,” model ZY-4182 also fits the transcription budget and has two revisions. The candidate asks for clarification. In a separate case, “connects via 802.3” identifies the only Ethernet model, but both readers missed the clue.

The unseen-wording family uses expressions such as “patch lead to the switch,” “joins the shop's SSID” and “type-B data socket,” absent from the parser lexicon. The baseline recovered 44/100 by proximity while the candidate asked for clarification in all 100. The prescribed one-edit noise model, reliable feature descriptions, templated English and catalog composition limit generalization. This measures two deterministic lookup policies, with no human or language-model performance data.

Authored and smoke-tested by the dedicated catalog-codes research agent.
