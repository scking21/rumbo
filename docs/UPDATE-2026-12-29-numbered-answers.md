# 0.3.91 · Short answers keep their questions

Claude Code plugin 0.3.91, built on 0.3.90. An agent often ends with "1. Redis or Postgres? 2. Email alerts? 3. Which region?" and gets "1 postgres, 2 yes, 3 us-east" back. Those are three decisions, and the record took them down wrong.

**Each numbered answer goes with its question.** Before: "1. Postgres" was filed as the answer to the last question, the one about the region, and three answers became one line. After: each answer is a proposal of its own with the question it answers. `1b 2a` finds the options listed under each question.

**A pick says what was picked.** Before: "2" was recorded as "2", and a later session could not know what that was. After: the proposal reads `"2" (that is: "Patch it in place")`, and the recorded item says so. This works for "option B", "the second one" and "let's go with 3" too.

**A second "yes" is a second decision.** Before: once one item quoted "yes", every later "yes" was taken as recorded already and never proposed. After: a bare yes is kept with the question it answers.

**Questions left open are named.** When a numbered reply skips a question, the hook says which one, so the agent goes on with its suggested answer as a stated assumption instead of losing it.

## Measured

| | 0.3.90 | 0.3.91 |
| --- | --- | --- |
| Answers proposed with the right words, question and option, 29 replies labelled before the rules were written | 0 of 38 | 38 of 38 (37 on the first run) |
| Same, 17 fresh replies written after the first version | 0 of 29 | 29 of 29 (20 on the first run) |
| Wrong or unwanted proposals, both sets | 27 | 1 (5 on the first run) |

The same author wrote the replies and the rules. The first run of the fresh set is the fairer guide to new wording: about two in three. The one left over is "It took 3 hours last time.", which 0.3.90 proposed too. The proposals for every user turn of eval cases 01 to 27 are unchanged.

Tests: `rumbo/tests/test_numbered_answers.py`, with the replies in `rumbo/tests/fixtures/numbered-answers.json`.

To roll back, return to the 0.3.90 commit on main. The record format is unchanged.
