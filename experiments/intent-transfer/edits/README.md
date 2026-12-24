# When a one-cell edit changes the rest of the schedule

A snapshot rewrite put the requested value in the right logical cell on **18 of 20** actionable requests. It also changed something outside the request on **15 of 30** frozen cases. A narrow edit can therefore pass a check of the requested value while undoing work elsewhere. Two editors that changed the current document in place preserved independent content on all 30. Their difference was which edits they could complete.

| Frozen single-request result | Rewrite captured snapshot | Resolve live slot | Patch by stable IDs |
|---|---:|---:|---:|
| Requested value on the intended row and field, with apply decision | 18/20 | 13/20 | 14/20 |
| Exact decision and full current artifact | 14/30 | 23/30 | 24/30 |
| Cases with any change outside the request | 15/30 | 0/30 | 0/30 |
| Correct clarification with no change | 5/10 | 10/10 | 10/10 |
| Unnecessary clarification | 1/20 | 7/20 | 6/20 |

All three received the original display, the current artifact, and the same request in words. The rewrite edited an exact copy of the original display. The live updater re-resolved row and field on the current display, checked uniqueness and guarded against changed IDs or an intervening value change. The anchored updater captured the unique row and column IDs at request time, looked them up again, and checked the old value before replacement. This tests a stale-snapshot rewrite. A full-document writer that reads and faithfully preserves the latest artifact can also avoid collateral changes.

**Why the small difference between the precise editors matters.** The anchored editor completed seven requests that the live updater blocked, including a moved ordinal, a retitled row, a renamed column, and a formerly unique label that acquired a duplicate. The live updater completed six that the anchored editor blocked. Four had missing or duplicate IDs despite unique requested names. Two explicitly referred to a new or current row. Both editors honored the ten cases requiring clarification. In E04, changing the room in the old snapshot also removed a footer signoff and an evidence entry, reverted the footer note, and restored a different row’s old room. [Requests and expected artifacts](fixtures.json) · [Per-request changes](results/single.jsonl)

| Independent requests issued against one view | Rewrite captured snapshot | Resolve live slot | Patch by stable IDs |
|---|---:|---:|---:|
| Same final document in either order | 0/8 | 7/8 | 8/8 |
| Both orders produce the correct document and apply both requests | 0/8 | 5/8 | 7/8 |
| Individual orders completed correctly | 0/16 | 11/16 | 14/16 |

In P3 one person renamed “Harbor review” while another changed its due date using the old name. Applying the rename first blocked the live updater’s second request. Applying the due date first succeeded. ID anchoring retained the intended row in both orders. In P6 ID anchoring gave identical results in both orders because it consistently declined the edit to a row without an ID. [Both orders and intermediate diffs](results/pairs.jsonl)

## Independent wording exposed a common failure

A second author supplied two unedited requests. The editor code was hashed before they were opened. **All three editors decoded 0/2.** For “the row I saw second,” every editor left a valid requested change undone. All three also left an ambiguous current sheet untouched because the parser failed before examining its duplicate titles. Thus the independently written cases yielded one correct disposition out of two for each editor, zero completed edits, and zero demonstrated ambiguity diagnoses. The 30 main cases share an author with the bounded English decoder. They measure editing once the request can be parsed. The two blind cases expose a separate dependency on how the request is expressed. [Blind requests and gold](blind.json) · [Editor freeze](EDITORS.sha256)

## Reproduce and audit

From this directory run `python3 -B replay.py` using Python 3.10 or later. It verifies the frozen protocol, fixtures, implementation hashes, upstream corpus and blind inputs, then recomputes and compares every recorded result offline. Four development examples are reported separately. The scorer checks an actionable cell at its logical identity in the output, even when a writer moved the row back. For collateral it masks the authorized current-document pointer and compares the entire remaining artifact. Object property order is immaterial and array order is meaningful. Raw logs contain each decision, pointer operations or clarification reason, positional before/after diffs, and output fingerprints. [Protocol](PROTOCOL.md) · [Replay](replay.py) · [Summary](results/summary.json)

The same patch transport passed **34/34** eligible upstream JSON Patch tests. The published source contains 95 entries. The fixed filter includes every enabled entry with an expected output or error whose operations are all `test` or `replace`, including empty patches. The other operations are outside this editor. This external check exercises transport semantics. The constructed and blind requests above supply the evidence about intent. [Pinned upstream suite](https://github.com/json-patch/json-patch-tests/blob/2a928f9044aad35c74e2788d498bcf2c6b91adea/tests.json) · [Case-level transport replay](results/transport.jsonl)

These are purposeful synthetic schedules with one text cell per request. Their frequencies cannot estimate incident rates. The test assumes stable IDs identify the same logical entities across revisions. In production, continuity and atomic comparison against the actual current artifact would need separate evidence. No model-generated revisions, service writes, human acceptance decisions, or Rumbo production paths were exercised.
