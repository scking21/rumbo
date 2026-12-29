# 0.3.107 · A rule used as the goal's words is not lost

Claude Code plugin 0.3.107, built on 0.3.106. To start a record, the agent gives the goal and a quote of yours for it. When it is told to start one because of a decision you just made, it often quotes that decision: "And the CSV stays as it is, we never write to it." Rumbo then took the sentence as already kept, since the goal quoted it, and never offered it as a decision. The rule itself was in no item.

**It is offered all the same.** When the words given for the goal are a single sentence that sets a rule or a limit, puts something off or rules something out, Rumbo still lists it as a decision. A goal such as "Let's book the hall for March 12" is not listed twice, as before.

## Measured

Live sessions in Claude Code 2.1.358 with Haiku: six messages that build a small Python tool, with nine decisions.

| | 0.3.106 | 0.3.107 |
| --- | --- | --- |
| The rule about the CSV kept | 0 of 10 | 10 of 10 |
| All decisions kept | 43 of 90 | 61 of 90 |
| Sessions with a record | 9 of 10 | 10 of 10 |

Of the 29 still missed, 20 are the two limits for the README in the last message and 9 are "Ties go to the shorter trail", which Rumbo does not read as a decision.

I also tried a line that asks the agent to add what else a message decides. It made no difference in 10 sessions, so it is not in this version.

I found this with the same six messages that it was measured on. The proposals on 271 lines of the eval conversations are unchanged.

Tests: `rumbo/tests/test_init_transcript.py`.

To roll back, return to the 0.3.106 commit on main.
