# 0.3.96 · A wording rule holds in the answers too

Claude Code plugin 0.3.96, built on 0.3.95. Since 0.3.90 a text you ruled out, such as an em dash, is held before it reaches a file or a command. The agent's answers to you were not checked, so you had to point it out yourself.

**The agent is told at your next message.** Before: nothing. After: `rumbo: your last answer used what the user ruled out:` with the text, the words around it, how often, and your own sentence. It is told to keep it out from then on and not to send the last answer again, so you never read the same answer twice.

**Only rules about wording count.** "No em dashes", "don't say honestly" and "never start with 'Great question'" cover answers. "No em dashes in commit messages" does not, and neither does "never use force push": an answer may say that it did not. Text in code, in quoted lines or in quotation marks is skipped.

The first answer that breaks the rule still reaches you. Holding it back would show you both versions.

## Measured

| | 0.3.95 | 0.3.96 |
| --- | --- | --- |
| Answers that break a rule, named | 0 of 22 | 22 of 22 |
| Answers that only mention the text, or a rule for another place, wrongly named | 0 of 24 | 0 of 24 |
| Prompt hook, record with such a rule and a 640 KB transcript | 38 ms (0.3.91) | 40 ms |

These are 46 rules and answers I wrote, in three sets. On their first runs 38 were right (16 of 16, 11 of 16, 11 of 14), so expect about four in five for wordings nobody tried yet. Agents were not run with it, so how much less often a rule is broken is not measured.

Tests: `rumbo/tests/test_reply_breaks.py`.

To roll back, return to the 0.3.95 commit on main.
