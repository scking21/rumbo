# Post-hoc correction to the modal receipt contract

An independent audit found that the frozen v1 replay stopped on syntactically invalid JSON or an unknown response ID. The study protocol says that missing, duplicate and malformed responses count as incorrect. This additive v2 normalizer implements that rule before passing the resulting roster to the original endpoint grader. The original study's hashes, receipts, code and scores are preserved. All 54 archived judgments reproduced byte for byte at the score-file level. Ordinary readers scored 24/27 and precision readers scored 26/27. The historical replay produced zero diagnostics. [Historical receipt audit](historical-audit.json)

The scorer uses the frozen assignment roster as its denominator. Each expected desk and response ID yields exactly one judgment. A single valid, uniquely assigned response is graded normally. A missing response, duplicate response, or attributable record with malformed fields yields an invalid judgment and counts as incorrect. A missing desk receipt invalidates its entire roster. Extra fields, Boolean or out-of-range citations, more than three citations, and missing required fields make an attributable record malformed.

Unparseable JSON, a missing or conflicting ID, and a valid ID submitted to the wrong desk produce a line-numbered diagnostic. These records cannot fill an expected slot. If there are multiple possible owners, the scorer leaves the record unassigned. It does not infer an owner from line order or apparent ID text in broken JSON. Expected IDs without a valid response remain incorrect. An extra unassignable line adds no case to the denominator and does not erase a separately valid response. Conflicting ownership in the assignment roster itself stops grading because a unique denominator cannot be established. Diagnostics contain only line numbers, known assignment IDs and fixed reason codes.

Use Python 3.11 or newer. From the published `continuation/modal/contract` directory, run the tests and replay with the same pinned annotation file used by the parent study.

```sh
python test_contract.py --modal .. --source /tmp/modal-replay/annotations.json
python replay_v2.py /tmp/modal-replay/annotations.json
sha256sum -c --quiet MANIFEST.sha256
```

To evaluate new receipt files, pass `--receipts PATH`, where files are named by their assigned desks. Use `--audit NEW_FILE` and `--results NEW_FILE` for the diagnostic and score outputs. The normalizer writes derived receipts into a temporary directory. The original scoring logic runs there. Historical replay verifies the archived receipt hashes before normalization and compares the rendered score file with the original result.

Ten unit tests cover malformed JSON, nonstandard JSON numbers, unknown IDs, duplicates, omissions, ambiguous ownership, malformed fields and missing desks. The integration test reproduces all 54 historical observations, then damages five assignments in a temporary receipt. Exactly those five count as invalid and all 49 other observations match the original. [Tests](test_contract.py) · [Normalizer](normalize_v2.py) · [Versioned replay](replay_v2.py)
