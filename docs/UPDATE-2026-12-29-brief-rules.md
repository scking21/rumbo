# 0.3.87 · The rules in a brief are kept

Claude Code plugin 0.3.87, built on 0.3.86. A session often starts with a goal and a list of rules. Those rules are what the rest of the session is held to, and most of them never reached the record.

**Each rule in a list is proposed.** Before: the prompt hook read "- Never commit API keys." with its bullet, so the words that mark a rule were not where it looks, and at most two sentences came from any message. After: a list item is read without its marker, and under a heading such as "Rules:", "Constraints:" or "What I decided:" every item and every line like "**Length:** at most 4 pages" is proposed whole as the user's rule. A list headed as questions, known issues, notes or steps gets no such reading. A list gives up to 15 proposals. A long message without a list gives up to 5, where it gave 2.

**One command records them.** Before: `add` took one proposal at a time and needed a text for each, so 11 rules took 11 commands. After: `add --from P1-P11` records each as an item of its own in the user's exact words, all or none. The hook prints the command with the ids filled in.

**A bullet no longer negates the one under it.** Before: with "- Don't cite blog posts" above "- Compare at least 5 methods", and no full stops, the Stop gate blocked an item that quoted the second line: `UNVERIFIED: these words follow a negation in the same clause`. The user had said exactly those words. After: a negation reaches only its own item, the items nested in it, and the items of a list it leads into ("Do not use" above a list still negates every item). A dash in the middle of a line starts no item, so "Do not - and I mean it - spend $900" stays negated.

**The summary prints the user's words once.** When an item's text already is the user's sentence, the summary leaves out the `Recorded quote` line that repeated it. The summary goes to the agent with every prompt.

## Measured

| | 0.3.86 | 0.3.87 |
| --- | --- | --- |
| Rule lines proposed, 5 briefs labelled and frozen before the rules were written | 3 of 23 | 23 of 23 |
| Other lines proposed, same briefs, first score | 1 of 27 | 2 of 27 |
| Other lines proposed, after fixing those two | 1 of 27 | 0 of 27 |
| Commands to record the 11 rules of a sample brief | 11 | 1 |
| Summary in the prompt with those 11 rules recorded | 1274 characters | 681 characters |
| Summary with the 12 rules of a second brief | 1494 characters | 782 characters |

The same author wrote the briefs and the rules. The proposals for every user turn of eval cases 01 to 27 are unchanged from 0.3.86.

Tests: `rumbo/tests/test_list_items.py`; the briefs are in `rumbo/tests/fixtures/briefs/`.

To roll back, return to the 0.3.86 commit on main. The record format is unchanged.
