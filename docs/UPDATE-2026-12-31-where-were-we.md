# 0.3.112 · Where were we

Claude Code plugin 0.3.112, built on 0.3.111. Open a new session with "where were we" and the agent knows what you did yourself. Nothing in the files shows that you bought the domain or moved the server.

**What you report as done is kept.** "I bought pathfern.com", "The account was approved" and "Mara signed off" are proposed as done.

**What is done is shown.** Finished items were hidden from the summary, so one Sonnet session asked for a domain that stood in the record as bought. The latest eight now follow the open decisions, marked `[done]`, when there is room.

**Yesterday's order is not today's task.** "Start with the domain: suggest three names" was shown again in the next session, and Haiku offered names for a domain you had already bought. Such orders are no longer carried over.

**Your words stay your words.** When the agent recorded a sentence left over from an earlier session, the Stop hook said you had never said it, and the agent deleted it. The hook now knows it read that sentence in your message.

## Measured

Live runs in Claude Code 2.1.358: a first session, then a new one that is asked what is done and what is open. I read the answers by hand. The table counts how often the new session knew what you had done.

| | 0.3.111 | 0.3.112 |
| --- | --- | --- |
| Domain bought, Haiku | 1 of 6 | 6 of 6 |
| Domain bought, Sonnet | 5 of 6 | 6 of 6 |
| Server set up and DNS moved, Haiku | 0 of 6 | 6 of 6 |
| Server set up and DNS moved, Sonnet | 6 of 6 | 6 of 6 |

I built the change on the first conversation. The second one was new when I ran it.

Sentences: 63 of 70 reports are found and none of 74 lookalikes ("Paid plans get the export button"). I tuned the patterns on these. On the last 40 of them, before I had seen the result, it was 18 of 20 with 2 of 20 wrong.

One weakness: in the server conversation Haiku often filed "mail goes through Postmark" as done, although it also holds for later work. The new sessions still mentioned it.

Tests: `rumbo/tests/test_progress.py`. Two older tests said that finished items stay hidden; they now say that they are shown as done.

To roll back, return to the 0.3.111 commit on main.
