# 0.3.105 · A coding session gets a record too

Claude Code plugin 0.3.105, built on 0.3.104. Rumbo suggested starting a record when a message had planning words, dates or money in it, or three rules in one list. A coding session where you settle things one at a time ("Standard library only", "Miles are out", "The html export can wait") has none of these, so the suggestion never came. Some agents start a record on their own. Others do not, and then nothing else in Rumbo can work.

**The third decision starts it.** Rumbo now counts the decisions in your messages. At the third one in a session it tells the agent to start a record and quotes what you just said. It does so once. Only the count is stored, never your words.

**Three more wordings are read:** a decision that opens with "And" ("And no Docker"), a limit inside a request ("Write a summary, 200 words max") and what to leave out ("Leave dark mode out for now").

## Measured

Live sessions in Claude Code 2.1.358: six messages that build a small Python tool, with nine decisions among them.

| | 0.3.85 | 0.3.104 | 0.3.105 |
| --- | --- | --- | --- |
| Haiku: sessions with a record | 0 of 6 | 0 of 6 | 7 of 8 |
| Haiku: decisions kept | 0 of 54 | 0 of 54 | 35 of 72 |
| Sonnet: sessions with a record | 5 of 5 | 5 of 5 | 3 of 3 |
| Sonnet: decisions kept | 45 of 45 | 43 of 45 | 27 of 27 |

So this helps an agent that does not start a record by itself. Sonnet did so in every session here, and none of the versions since 0.3.85 made it keep more. In a planning conversation of five messages Sonnet kept 41 of 42 decisions with 0.3.85 and 28 of 28 with 0.3.104. The better reading of single sentences in 0.3.86 to 0.3.102 therefore shows up with an agent that relies on what Rumbo proposes, not with one that records by itself.

I wrote the messages and changed the wordings above after seeing what Haiku missed in them. Longer sessions and Opus were not tested. The Sonnet run for 0.3.105 was made before the last two wordings were added.

A message in a project without a record takes 46 ms instead of 38 ms until the suggestion has been made.

Tests: `rumbo/tests/test_start_nudge.py`, `rumbo/tests/test_statements.py`.

To roll back, return to the 0.3.104 commit on main.
