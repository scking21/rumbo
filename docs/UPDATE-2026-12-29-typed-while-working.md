# 0.3.89 · What you type while the agent works is caught

Claude Code plugin 0.3.89, built on 0.3.88. Steering often happens in the middle of a turn: "use Postgres, not MySQL" while the agent is already editing. No prompt hook runs for such a message, so its decisions were never proposed for the record, and a later session did not know them.

**The next file write shows them.** Before: nothing. After: before the agent's next write, the write hook adds the decisions in what you typed since the last look, in your exact words, with the command that records them. The write goes ahead; it is not held for this. If no file is written before your next message, the prompt hook shows them first, above that message's own.

**Each message is looked at once.** A marker per session holds how far the transcript was read, so the hooks read only what is new. Only words you typed count: messages from agents, scheduled tasks and the app are left out. A subagent's write leaves them for the main agent, which keeps the record.

## Measured

| | 0.3.88 | 0.3.89 |
| --- | --- | --- |
| Deciding turns typed while the agent works that are proposed, of the 75 in `short-turns.tsv` | 0 | 62 |
| Other turns proposed, of 105 | 0 | 1 |
| Write hook, usual write (median of 15) | 39 ms | 35 ms |
| Write hook, one write after 50 MB of new transcript | 35 ms | 78 ms |

Of the 13 deciding turns still missed, 2 answer a question the agent asked at the end of a turn, which a message typed in the middle of one does not, and 11 are statements the sentence rules do not know in any message ("Mapbox is out.", "Two decimals everywhere."). Part of these turns was in view while the sentence rules of 0.3.86 were written, so the share says that the path works, not how well the rules do on new text.

Tests: `rumbo/tests/test_midturn_messages.py`.

To roll back, return to the 0.3.88 commit on main. The record format is unchanged.
