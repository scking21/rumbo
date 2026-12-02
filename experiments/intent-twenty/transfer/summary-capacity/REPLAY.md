# Replay the transfer experiment

The first model submissions are fixed in `raw/E1.json`, `raw/E2.json`, `raw/D1.json` and `raw/D2.json`. The experiment used separate fresh contexts for these four roles. The ambiguity reviewer, answer scorer and exploratory source auditor were separate fresh contexts too. Each writer and reader was instructed to inspect only their own packet, in presented order, and to save the first response once. The surrounding JSON file convention supplies record IDs and stores outputs without adding case-specific hints.

1. Use Python 3 in this directory. Run `sha256sum -c frozen/SHA256SUMS` to verify the original sources, complete key and design.
2. Run `python replay.py all`. It reads the two original writers, reconstructs both reader packets, reads the original reader answers, reconstructs the masked scoring packet, applies the independent first judgments and writes `results/items.csv` and `results/totals.json`.
3. Run `python source_audit_packet.py` to regenerate the unlabelled source-audit stimuli and the audit crosswalk. Run `python summarize_audit.py` to compute the exploratory counts from the auditor’s fixed item judgments.
4. Inspect `raw/item_audit.md` for the pre-score item review and `raw/judgments.json` for the answer scorer's classifications. Token R064 documents the conditional-relationship judgment discussed in the report. `raw/faithfulness.json` contains the separate source-to-handoff assessment including borderline readings.
5. After rebuilding, run `sha256sum -c MANIFEST.sha256` to verify against the packaged dataset. `summary-capacity.zip` is a snapshot of these files with relative paths.

The replay recalculates scores from the submitted outputs. A new model run is a replication and may generate different text. For a replication, give each fresh writer only its original numbered writer packet, then build new reader packets from those new submissions. Use new contexts for readers and scoring. Keep replicates in a separate directory to preserve this study.
