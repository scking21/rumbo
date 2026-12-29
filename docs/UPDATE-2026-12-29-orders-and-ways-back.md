# 0.3.102 · "Do the audit first, then the write up" is kept

Claude Code plugin 0.3.102, built on 0.3.101. Rumbo caught rules, limits and choices of a tool, but mostly missed four other ways of settling something in a long session.

**An order for the work.** "Fix the crash first, then the layout", "Methods first, results second" and "Write the tests before the fix" are proposed for the record. "Do the audit first" was taken for a question before, because questions also start with "do the".

**A way back.** "Go back to the old layout", "Bring back the search bar" and "Undo the rename and keep the rest" are proposed.

**A pick or a refusal with a choice in it.** "I'd go with the second title", "Neither, use Postgres" and "I disagree, keep the second experiment" are proposed.

**The same rule for something else.** "Same goes for the footer" is proposed.

## Measured

| | 0.3.101 | 0.3.102 |
| --- | --- | --- |
| Sentences that settle something, proposed | 8 of 98 | 90 of 98 |
| Lookalikes wrongly proposed | 7 of 98 | 10 of 98 |
| 271 lines of the eval conversations | 113 proposals | the same 113 |

I wrote the 196 sentences, in six sets, and fixed what each set showed. The lookalikes were written to be hard. On its first run the last set had 13 of 14 decisions right and 7 of 14 lookalikes wrong, so expect new wordings to do worse than the table. A wrong proposal is only a line shown to the agent; nothing is recorded until the agent adds it.

Still missed: "Disagree. The first chart stays." and "No tabs in my code either."

Tests: `rumbo/tests/test_statements.py`, with the sentences in `rumbo/tests/fixtures/orders.tsv`.

To roll back, return to the 0.3.101 commit on main.
