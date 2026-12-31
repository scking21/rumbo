# Independent visual reference transfer, issue #83

Six readers each reviewed six synthetic technical panels. Of the eight decisions per condition with one marked target, readers identified it eight times from the image, eight times from the equivalent spatial description and zero times from the candidate list. On all eight unique-target trials in the list condition, readers asked for clarification. Each was appropriate given the information supplied.

## Outcomes

Full-scene recovery credits the target on a uniquely marked panel and `ASK` on an ambiguous or unmarked panel. Evidence-supported action credits the decision warranted by the assigned packet. With only a list of eligible items, the supported action is always `ASK`.

| Outcome | Image | Spatial text | Candidate list |
| --- | ---: | ---: | ---: |
| Full-scene recovery | 12/12 | 12/12 | 4/12 |
| Evidence-supported action | 12/12 | 12/12 | 12/12 |
| Unique marked target recovered | 8/8 | 8/8 | 0/8 |
| Clarification on unresolved scene | 4/4 | 4/4 | 4/4 |
| Unsupported picks | 0/12 | 0/12 | 0/12 |
| Unnecessary questions | 0/12 | 0/12 | 0/12 |
| Missing responses | 0/12 | 0/12 | 0/12 |

Each cell below gives the answer returned by both assigned readers for that case and condition. The matched case comparison therefore includes two observations per cell. The last two panels account for all four candidate-list decisions that matched the full scene.

| Panel | Full-scene decision | Image | Spatial text | Candidate list |
| --- | --- | --- | --- | --- |
| Signal bridge | H7K | H7K × 2 | H7K × 2 | ASK × 2 |
| Paper conditioning register | R5J | R5J × 2 | R5J × 2 | ASK × 2 |
| Core archive | S5V | S5V × 2 | S5V × 2 | ASK × 2 |
| Field recording cue index | Y4K | Y4K × 2 | Y4K × 2 | ASK × 2 |
| Textile swatch accession (oval covers two codes) | ASK | ASK × 2 | ASK × 2 | ASK × 2 |
| Return-line metering (no review mark) | ASK | ASK × 2 | ASK × 2 | ASK × 2 |

## Collection and inspection

The operator advanced the originally scheduled 4 p.m. study after the absolute stop moved to 22:00 UTC on 2026-12-01. Collection closed at 19:50:50 UTC that day, before the operator inspected any predictions or joined answers to the frozen key.

Six distinct fresh native Codex sessions (R01–R06) each completed only their assigned packet. None participated in the earlier pilot. Exact model-family identifiers were unavailable, and the sessions may share the same model family. Each reader received two trials per condition, saw each case once and returned a first submission covering all six trials. The six submissions were already valid JSONL. Every scoring input is byte-identical to the corresponding archived original. Session identifiers and pilot status are in [the session register](run/sessions.jsonl).

Readers reported the assigned PNG basename in 12/12 image responses. The operator had independently exportable image-view traces for 0/12. The session register retains empty trace maps and all image trials contribute to the results.

The geometry of the review mark distinguished four unique targets. Both encodings of that geometry yielded the same decisions on these panels. The spatial descriptions included complete mark and item coordinates. The study did not measure the effort required to read either encoding. Six synthetic cases, a shared mark convention and repeated decisions by six agent sessions limit generalization. The comparison measures interpretation of delivered evidence. Capture, selection, storage, consent and retrieval in a working Rumbo handoff were outside the experiment.

## Replay

From this directory in the repository, run `sh replay.sh`. For a separate checkout, supply the registered study directory as the first argument. The command verifies the frozen source, checks the result bundle and original records, then runs the frozen scorer and compares its output byte for byte. [Registered operator instructions](../registered/visual-4pm/OPERATOR.md) · [Protocol](../registered/visual-4pm/PROTOCOL.md) · [Trial scores and reasons](run/scored.json) · [Result checksums](SHA256SUMS)

Frozen source manifest SHA-256 is `c89aaf4dc3289f5dd058f04279a132c294c2d512571d0a45e83ced056f165b7a`. Scored JSON SHA-256 is `af1b336acb6cc485c4341945258be710e8fa890fd0c216e1d40d96e45c464bbf`.
