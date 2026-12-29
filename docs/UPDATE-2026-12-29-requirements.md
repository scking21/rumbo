# 0.3.100 · Requirements in everyday words

Claude Code plugin 0.3.100, built on 0.3.99. "Never publish without asking" was offered for the record. "Ask me before you publish" was not, and neither was "The summary must fit on one page".

**What something has to be, and when to ask you, is caught.** Before: nothing for most of these. After: a proposal.

- When to ask: "Ask me before you delete anything", "Only commit when I say so"
- What it has to be: "The page should fit on one screen", "The report needs an executive summary"
- What you do without: "We don't need authentication", "Let's not rewrite the parser", "Ok, but without the logo"
- How to count: "Treat empty cells as missing", "Assume no internet connection", "Count each patient once"

"It should be fixed now" says what is likely, not what you want, and is no longer offered.

**A short message may hold three decisions, not two.** With more sentences read as decisions, a budget was pushed out of one eval message by a deadline in it.

## Measured

| | 0.3.97 | 0.3.100 |
| --- | --- | --- |
| Requirements, proposed | 9 of 85 | 71 of 85 |
| Lookalikes that decide nothing, wrongly proposed | 6 of 75 | 4 of 75 |
| Eval conversations, 271 lines | 113 proposals | 115, both new ones right, none lost |
| Labelled short messages from 0.3.86, decisions and others | 68 of 75, 1 of 105 | 68 of 75, 1 of 105 |

I wrote the sentences, in four sets. On its first run the last set had 17 of 18 decisions, and 9 of its 16 lookalikes were wrongly proposed. Those are fixed, but new lookalikes will get through more often than the table says. A wrong one costs the agent a line that it is told to skip.

Tests: `rumbo/tests/test_statements.py`, with the sentences in `rumbo/tests/fixtures/requirements.tsv`.

To roll back, return to the 0.3.99 commit on main.
