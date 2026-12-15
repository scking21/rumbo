# December 15: propose the user's decisions as they say them (Claude adapter 0.3.67)

Every Rumbo check needs a record that holds the user's decisions. In practice the record stays empty. Across 358 local Claude Code transcripts on the owner's machine there was 1 live record and no checks. Recording a decision meant hand-editing JSON with the user's exact words, and agents skipped it.

0.3.67 lets the prompt hook propose the decisions instead:

```text
rumbo: this message may hold decisions the record does not have yet (the user's exact words):
P1 [deferred] "Let's not book the ropes course yet."
P2 [commitment] "From now on, keep every session under 75 minutes." (scope: From now on)
Record the ones that affect later work: python3 ".../record.py" add --record ".../record.json" --from P<n> --text "<what it decides, in your words>" ...
```

`record.py add --from P2 --text "Sessions stay under 75 minutes"` appends the item, validated. The item carries the sentence exactly as the Stop gate's quote check will look for it, so its provenance passes.

## What it reads

- Only the user's typed words. Notifications, shell output, subagent hand-backs, session briefs, pasted text, quoted reply lines and fenced code are dropped, as are the prompts the app writes ("Please continue from where you left off").
- A sentence is proposed when it looks like one of these:
  - a deferral, rejection, standing rule, correction or trial;
  - a preference or an uncertainty;
  - a first-person choice or assent ("let's keep", "yes, go with");
  - the goal;
  - a value with a constraint word.
  Questions, requests to continue and complaints are not proposed.
- A short reply to the agent's either/or question is proposed as the answer to it. So is an option the user picked in a question dialog, together with its question.
- A correction, rejection, deferral or rule names the in-force items it may change, found the way `corrections` and `lookup` find them.
- At most 2 sentences come from one prompt. Each proposal is shown once; after a compaction, the session's unrecorded proposals are shown again.
- Sentences the record already quotes, and ones the agent dismissed (`record.py dismiss P<n>`), are not proposed. An item written by hand that quotes a proposal settles it. A sentence that negates a quoted one is proposed, since it reverses it. The same pick for two questions is two proposals.

Nothing blocks. Unrecorded proposals lapse after 14 days and lose their words. They are kept in `.rumbo/pending.json` beside the record, which already holds the user's words.

## Measurements

The labels mark each user turn as a decision or not. They were written by hand before the detector ran on each case.

| Set | Decisions found | Proposals that were decisions | Other turns flagged | Quotes the Stop gate failed |
|---|---|---|---|---|
| Case 26, held out (labels frozen before the first run, never tuned on) | 15 of 22 (68%) | 15 of 16 (94%) | 1 of 81 | 0 |
| Evals 01–24, seen while tuning | 77 of 90 (86%) | 77 of 98 (79%) | 21 of 145 | 0 |
| The owner's real record turns, seen while tuning | 54 of 59 (92%) | 54 of 62 (87%) | 8 of 62 | 0 |

The cue rules were frozen before the held-out case was scored. Later changes touched only storage and display: settling by hand-written items, the post-compaction list, and the rule for which held quotes suppress a proposal. With those changes, the held-out scores are unchanged.

The prompt hook takes about 7 ms more with capture: a median of 85 ms against 78 ms, with a 6.3 MB transcript.

## Limits

- The cues are lexical. A decision phrased without one is missed. The held-out misses include "slip 2.4.0 to the 22nd" and "set VERSION to 2.3.2 and run the build".
- Some idioms and some text the user did not write still get through. "Never mind." or "Stop it!" can be proposed as a rejection, and "ok" or "Hmm" after an either/or question as its answer. Text in an unclosed block such as an IDE selection, a line pasted inside quotation marks, and a skill's own text pasted into a prompt can be proposed too. Dismiss them; nothing blocks.
- A proposal is a suggestion: the agent checks the suggested status and writes the item's text in its own words.
- The Codex adapter bundles only `record.py`. There, `add`, `pending` and `dismiss` exit with `CAPTURE_UNAVAILABLE`, and `show` proposes nothing until `capture.py` is bundled beside it.

## Also in this version

A write now names an undecided item by an id joined to other text, as in `I9-I10` or `item_I9`. In 0.3.66 only an id standing alone did, so such a write was not held.
