# 0.3.86 · Short decisions are proposed, goodbyes are not

Claude Code plugin 0.3.86, built on 0.3.85. Four problems that agents hit while using rumbo in live sessions.

**Short decisions reach the agent.** Before: the prompt hook proposed a sentence only when it held a cue word such as "let's", "keep" or "instead". "Postgres it is.", "No Redis.", "Option B.", "Slip 2.4.0 to the 22nd." and "Set VERSION to 2.3.2 and run the build." were passed over, so the decision was lost unless the agent wrote it down unprompted. After: a sentence of at most 14 words that names a choice, sets a value, renames something, limits a number or rules something out is proposed.

**A goodbye is not a decision.** Before: "Let's leave it there for today." and "I'll keep you posted." were proposed as commitments. After: a sentence about stopping, coming back or what the user does meanwhile is passed over. A decision after the goodbye still counts: "Let's stop here for today, but don't merge the branch yet." is proposed as deferred.

**A decision may name what it drops by its date.** Before: "Let's drop the October trip." could not retire a check on the October date. The record was refused with `RECORD_BAD_REF`, because any month in the decision's words was read as a possible new date, and the agent had to cut the user's words down. After: one plain clause that only drops something may name it by a date or amount the dropped items already held. A different date, a second clause, or a word such as "to", "by", "unless" or "instead" is refused as before, since it may be a new value.

**`dismiss` says what it did.** Before: it printed nothing. After: `DISMISSED P1 "Never mind.": it will not be proposed again`.

Also fixed: "Dr.", "Mrs.", "e.g." and similar no longer end a sentence, so a proposal quotes "Dr. Okafor can't come before May" whole.

## Measured

Labelled short turns in the style of coding and research sessions, kept in `rumbo/tests/fixtures/short-turns.tsv`. "Decisions" is how many deciding turns were proposed; "false" is how many other turns were.

| Set | 0.3.85 decisions | 0.3.86 decisions | 0.3.85 false | 0.3.86 false |
| --- | --- | --- | --- | --- |
| A, in view while the rules were written | 16 of 40 | 35 of 40 | 9 of 56 | 0 of 56 |
| B, written after the rules were frozen, first score | 8 of 35 | 29 of 35 | 3 of 49 | 5 of 49 |
| B, after fixing the plain mistakes it showed | 8 of 35 | 29 of 35 | 3 of 49 | 1 of 49 |

The first score of set B is the fair one. The same author wrote the rules and both sets, so real sessions may differ. Over every user turn of eval cases 01 to 27, the proposals are the same as before except that one goodbye is gone and two sentences that start with "Dr." are quoted whole.

Still missed: statements with no verb of choosing, such as "MIT license.", "Two reviewers." or "The cache expires after 24 hours."

Tests: `rumbo/tests/test_capture.py` (the labelled turns, a decision after a goodbye, titles, `dismiss`), `rumbo/tests/test_check_dropped.py` (8 decisions that name what they drop, 14 that may set a value).

To roll back, return to the 0.3.85 commit on main. The record format is unchanged, but 0.3.85 refuses a check that such a decision dropped.
