# 0.3.99 · When you change your mind, the old decision goes

Claude Code plugin 0.3.99, built on 0.3.98. In November you say "Never use Redis". In December you say "Let's use Redis after all". Both were offered for the record, but nothing said that the second undoes the first, so a later session could find both and follow the wrong one.

**The old decision is named.** Before: `"Let's use Redis after all."`. After: `"Let's use Redis after all." (may change I1)`. The agent records the new one as a replacement of I1, and only the new one stands. This covers

- what you had ruled out or put off, which was never looked at before
- another value for the same thing: "at most 5 slides", then "up to 8 slides is fine"
- another choice: "host it on Netlify", then "host it on Vercel", or "call it Beacon instead of Harbor"

**Some sentences only decide because of what you said before.** "Emojis are fine in the README" is small talk, unless the record says "No emojis in the README". Now it is offered in that case, and only then.

## Measured

| | 0.3.97 | 0.3.99 |
| --- | --- | --- |
| Changed minds that name the old decision, 57 pairs | 7 | 49 |
| Unrelated pairs that name it by mistake, 51 pairs | 2 | 1 |
| The same sentences against one record of 56 decisions: right one named | 7 of 57 | 49 of 57 |
| Other decisions named beside it, over 108 sentences | 6 | 5 |
| Time per sentence with that record | 0.8 ms | 3.6 ms |

I wrote the pairs, in four sets, each after the fixes for the one before. On its first run the last set had 9 of 14 right and no mistake, so expect about two in three for wordings nobody tried yet. The agent still decides what is replaced; the name is a suggestion.

Tests: `rumbo/tests/test_reversals.py`, with the pairs in `rumbo/tests/fixtures/reversals.tsv`.

To roll back, return to the 0.3.98 commit on main.
