# 0.3.94 · What you put off comes back on its day

Claude Code plugin 0.3.94, built on 0.3.93. "Hold off on dark mode until Monday" went into the record as a sentence. On Monday nothing happened: the record did not know that Monday had come, and by the next week the sentence no longer said which Monday was meant.

**A decision keeps its day.** Before: the proposal was the sentence alone. After: the day is read when you say it, while "Monday" has one meaning, and shown with its weekday so a misreading is visible: `[deferred] "Hold off on dark mode until Monday." (until Mon 2027-01-04)`. Deadlines work the same way: "by Friday", "slip the release to the 22nd", "wait two weeks".

**The day brings it up.** Before: silence. After: at the first message of a session, the agent is told which put off decisions are back and which deadlines are tomorrow, today or up to two weeks past. It mentions them in one line and records what you say. Each is told once per session, and once more on the day itself.

**"Don't touch billing until January 15" is put off, not turned down.** Before: it was suggested as rejected, which never comes back. After: it is suggested as deferred, with its day.

A sentence that names a day for another reason ("use the March 5 snapshot", "don't deploy on Fridays") gets none.

## Measured

| | 0.3.93 | 0.3.94 |
| --- | --- | --- |
| Set A, 34 sentences labelled before the rules were written | no days | 34 right (33 on the first run; the miss was a wrong label) |
| Set B, 26 sentences written after them | no days | 25 right (18 on the first run) |
| Set C, 15 sentences written after set B was fixed | no days | 15 right (11 on the first run) |
| Wrong day or a day where there is none, first runs of the three sets | none | 3 of 75, all in set C |
| Sentences of eval cases 01 to 27 that got a day | 0 | 6, all right |
| Prompt hook, record without days (before: measured on 0.3.91) | 46 ms | 39 ms |
| Prompt hook, record with a day | not possible | 45 ms |

The same author wrote the sentences and the rules, so the first runs are the fairer guide: about three in four new wordings are read, and most misses give no day rather than a wrong one. The one miss left is "Keep the old endpoint alive for three months", because "keep logs for 30 days" has the same shape and means something else. Times are medians of 21 runs and vary by a few milliseconds.

Tests: `rumbo/tests/test_due.py`, with the sentences in `rumbo/tests/fixtures/due-dates.tsv`.

To roll back, return to the 0.3.93 commit on main. An older version ignores the `due` field.
