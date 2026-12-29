# 0.3.109 · The agent looks back when Rumbo hears nothing

Claude Code plugin 0.3.109, built on 0.3.108. Rumbo reads your messages with fixed patterns. Many decisions have no typical form: "I edit that file by hand too, so it has to stay readable", "Dates like 29 Dec, that's how I read them". It heard nothing in them, so it never suggested a record, and the next session knew none of it.

**The fourth message.** If a session has no record by your fourth message, Rumbo asks the agent once to look back over what you wrote: a rule, a limit, an option you turned down, something you put off. The agent decides whether there is any. If not, it goes on without a record.

**One rule per line.** Agents answered this by handing over your rules, one per line, as the words for the goal. Rumbo stored them there, where they count for nothing. Now each line becomes a decision of its own. Every line has to be in your own words from one of your messages; otherwise nothing changes.

## Measured

Live sessions in Claude Code 2.1.358 with six to nine messages each.

| | 0.3.108 | 0.3.109 |
| --- | --- | --- |
| To do list tool, Sonnet: decisions kept | 0 of 32 | 32 of 32 |
| To do list tool, Haiku: decisions kept | 0 of 32 | 23 of 32 |
| Comparing map formats, Haiku: decisions kept | 0 of 24 | 37 of 40 |
| Nothing settled, both: records started for nothing | not run | 0 of 12 |

The to do list conversation was written after the feature and run once. Of the nine decisions Haiku missed there, six are "Syncing between computers is for another day", which came after the record was started, and three are from one session that started a record without any item.

The sessions check what is recorded. That a later session follows the record was measured for 0.3.106 and 0.3.108.

Tests: `rumbo/tests/test_start_nudge.py`, `rumbo/tests/test_init_transcript.py`.

To roll back, return to the 0.3.108 commit on main.
