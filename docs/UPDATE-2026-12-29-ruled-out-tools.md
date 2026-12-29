# 0.3.101 · "No Redis" can stop an import of Redis

Claude Code plugin 0.3.101, built on 0.3.100. Since 0.3.90 a decision can hold exact text back from files and commands. The agent was only shown how for text in quotation marks, em dashes and the like. "Never use Redis for the queue" was recorded, and `pip install redis` went through.

**A tool you rule out by name is suggested too.** Before: the decision was only a line in the record. After: when the agent records "Never use Redis", "No GraphQL" or "Mapbox is out", it is shown the command that guards the name. Once it runs that command, the first write or command that adds the name is held, with your sentence as the reason. The same thing sent again passes, so a note that says why Redis is not used can still be written.

A name that only describes something else ("No Windows build"), a day, a person ("Don't email Dana") and "instead of Redis" are left alone. Tools in lower case, such as npm, are not recognised unless you put them in quotation marks or code marks.

## Measured

| | 0.3.97 | 0.3.101 |
| --- | --- | --- |
| Sentences that rule out a tool, right names suggested | 0 of 26 | 26 of 26 |
| Other sentences, a name wrongly suggested | 0 of 33 | 1 of 33 |

I wrote the 59 sentences, in three sets. The first runs of the second and third had 14 of 16 right and 4 of 20 wrong. The one still wrong is "Avoid Paris in August". The agent has to run the command for anything to be held; how often it does was not measured.

Tests: `rumbo/tests/test_forbids.py`.

To roll back, return to the 0.3.100 commit on main.
