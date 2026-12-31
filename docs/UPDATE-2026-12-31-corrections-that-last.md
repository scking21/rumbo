# 0.3.114 · Corrections that last

Claude Code plugin 0.3.114, built on 0.3.113. You correct the work once: "The docstrings are one line in this project", "You used feet, I write in meters". The next session follows it without being told again.

**House style counts as a decision.** Most corrections are not worded as rules. They say how you do things. Rumbo now proposes such a sentence when it names your work or the project, or when it answers something the agent just did.

**When in doubt the agent judges.** "We log in UTC" may be a rule or just news. Such a sentence is only quoted to the agent, which decides whether it holds for later work.

**One fault fixed.** When the agent started the record with your rule as the goal, the rule could get lost and the record stayed empty.

## Measured

Live runs in Claude Code 2.1.358. In session one the user corrects the style twice. Session two asks for one more piece and does not mention style. The table counts sessions in which the new piece followed every correction.

| | 0.3.85 | 0.3.113 | 0.3.114 |
| --- | --- | --- | --- |
| Small Python tools, Haiku | 0 of 6 | 0 of 6 | 7 of 8 |
| Small Python tools, Sonnet | 0 of 6 | 6 of 6 | 8 of 8 |
| Newsletter articles, Haiku | 0 of 6 | 1 of 6 | 10 of 10 |
| Newsletter articles, Sonnet | 0 of 6 | 6 of 6 | 10 of 10 |

The first version of this build got 5 of 6 with Haiku on the articles before I had adjusted anything to them.

House style in single sentences, 55 with and 59 lookalikes: proposed 9 before and 31 now, proposed or quoted for the agent 14 before and 50 now. Wrongly proposed 6 before and 6 now. I wrote these sentences and corrected the patterns with them, so expect less on yours.

Needless records in 30 sessions with nothing to keep: 3, as before.

Tests: `rumbo/tests/test_house_style.py`.

To roll back, return to the 0.3.113 commit on main.
