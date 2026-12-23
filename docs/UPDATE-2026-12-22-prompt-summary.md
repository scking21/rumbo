# 0.3.75 · A crowded summary leads with what the prompt is about

Claude Code plugin 0.3.75, built on 0.3.74.

Before: the prompt hook prints at most 1,500 characters of the record. Once the decisions no longer fit, it chose them by status and age alone, so every prompt got the same rows, and the decision the user was talking about could be missing.

After: the summary starts with up to five decisions that the prompt is about, then fills the rest as before. A short record, a prompt that names nothing in it, and the summary after a compaction are unchanged.

The math: `lookup --question` already ranks decisions by the words they share with a question, where a word counts for more when fewer decisions hold it. `show` now uses that ranking. BM25, a common search formula, was tried on the same cases and did no better, so no second formula was added.

Measured on 100 real cases where a user's later words replaced an earlier decision. Each earlier decision was put among others, half of them the ones that share the most words with it. The count is how often the summary showed the decision that those words were about to replace:

| Decisions in force | Before | After |
| --- | --- | --- |
| 15 | 72 | 75 |
| 25 | 51 | 67 |
| 40 | 32 | 47 |

The decisions are real, but the records they were put in were made for this test. In 53 of the 100 cases with 40 decisions the summary still misses it: the user's words and the recorded ones share too little.

Time: a record with 500 decisions and a prompt of 20,000 words takes 120 ms, against 80 ms without a prompt.

Tests: `rumbo/tests/test_intent_summary.py`.
