# 0.3.110 · Short sessions leave something behind

Claude Code plugin 0.3.110, built on 0.3.109. The look back of 0.3.109 comes with your fourth message. A session that ends before that left no record, and the next one started without your rules.

**Asked at the first sign.** When a sentence of yours has a word that rules often have ("has to", "nothing", "stick to", "everything I read"), Rumbo quotes it once per session and asks the agent whether it holds for later work. These words decide nothing by themselves. The agent does. The fourth message still asks again if there is no record by then.

**Also with a record.** Up to two such sentences per message are quoted for the agent when Rumbo's patterns do not read them as a decision. This happened on 16 of 271 messages of the eval conversations.

**Rules named as the goal.** The agent often hands over your rules as the words for the goal. 0.3.109 took them as decisions when they came from several messages. Now sentences that stand side by side in one message count too, and so does a single rule.

**A wrong reading is gone.** "Nothing may ever wait for input" was proposed as something put off, because of "wait for".

## Measured

Live runs in Claude Code 2.1.358. A first session, then a new one that writes a second tool. The table counts how often the second tool follows the rule.

| | 0.3.109 | 0.3.110 |
| --- | --- | --- |
| Two messages, dates like 29 Dec, Sonnet | 4 of 8 | 12 of 12 |
| Two messages, dates like 29 Dec, Haiku | 0 of 8 | 10 of 12 |
| One message, stay with bash 3.2, Sonnet | 3 of 8 | 11 of 12 |
| One message, comments in Dutch, Sonnet | 0 of 8 | 12 of 12 |
| One message, stay with bash 3.2, Haiku | 3 of 8 | 8 of 12 |
| One message, comments in Dutch, Haiku | 0 of 8 | 2 of 12 |

After one message Haiku started a record in only 2 of 12 sessions, so most of its gain on bash 3.2 may be chance. In the second test I removed the first script before the second session, so that only the record could carry the rules over.

In 30 sessions with nothing to keep, three got a record, all with Sonnet and all in the same conversation ("It should never return None for an empty list"). Haiku started none.

I wrote the conversations. The second test was new when I first ran it and showed that rules side by side were lost; I fixed that and ran it again.

Tests: `rumbo/tests/test_start_nudge.py`, `rumbo/tests/test_init_transcript.py`, `rumbo/tests/test_capture.py`.

To roll back, return to the 0.3.109 commit on main.
