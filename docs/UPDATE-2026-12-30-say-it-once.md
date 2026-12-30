# 0.3.111 · Rumbo says it once

Claude Code plugin 0.3.111, built on 0.3.110. With each message you send, Rumbo put the whole record and a paragraph of guidance into the conversation again. In a long session that is a lot of repeated text, which counts toward your usage and brings the next compaction closer.

**Only what is new.** After the first message, the summary shows open problems, decisions that are new or changed, and up to five that your message is about. The rest is one line with their ids, marked as still valid.

**Everything again when it is needed.** After a compaction, and every eighth message, the whole record is listed again. A decision that did not fit the first time is never called listed; it comes with the next message.

## Measured

Live runs in Claude Code 2.1.358. Text the hook added per message, in characters, and whether the decisions were kept.

| | 0.3.110 | 0.3.111 |
| --- | --- | --- |
| Twelve messages, Haiku | 1716 | 714 |
| Twelve messages, Sonnet | 1640 | 671 |
| Four messages, record of 45 decisions, Haiku | 2441 | 1239 |
| Four messages, record of 45 decisions, Sonnet | 2441 | 1231 |
| Rules from the first message kept in the last three files | 10 of 10 sessions | 10 of 10 sessions |
| Four old decisions followed in the fourth message | 16 of 16 sessions | 16 of 16 sessions |

Nine messages with a compaction in the middle, four sessions per model: the rules from before it held as well as with 0.3.110. One Haiku session of four missed one "Unsure:" line, with both versions.

I counted the hook's text, not the change in your usage. Opus was not run.

**A test that failed for no reason.** The Verify run of 0.3.92 failed once on a speed test for reading money, because the machine was busy. The test now takes the best of 40 short runs. Under full load it stays between 1.57 and 1.66 with a limit of 1.8; before, single runs went from 1.12 to 2.33.

Tests: `rumbo/tests/test_first_summary.py`, `rumbo/tests/test_money_reading.py`.

To roll back, return to the 0.3.110 commit on main.
