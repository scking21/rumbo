# 0.3.95 · A decision left unrecorded reaches the next session

Claude Code plugin 0.3.95, built on 0.3.94. When you decide something, the agent is offered your sentence for the record. If it was busy and did not take it, or the session ended first, the sentence waited in `.rumbo/pending.json` and was deleted after two weeks. The next session was never told.

**The next session sees it once.** Before: nothing. After: at its first message, the agent is shown up to five such sentences with the day you said them, records the ones that still hold, and asks you in one line when it cannot tell.

**What belonged to the old session stays there.** "Go ahead and delete the old tables", "don't push anything today" and "keep this task in the background" are not carried over. A permission you gave for one piece of work is not a permission for the next.

## Measured

| Said in session 1, not recorded | 0.3.91 | 0.3.95 |
| --- | --- | --- |
| Lasting decisions shown to session 2 | 0 of 10 | 10 of 10 |
| The same, shown again to session 3 | 0 | 0 |
| Permissions and session limits shown to session 2 | 0 of 5 | 0 of 5 |

The sentences are mine, not from your sessions. An agent sometimes skips a proposal because it is no decision; such a sentence is shown once more too, which costs a line. How often that happens in real use is not measured.

Tests: `rumbo/tests/test_carry_over.py`.

To roll back, return to the 0.3.94 commit on main.
