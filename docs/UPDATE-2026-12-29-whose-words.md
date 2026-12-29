# 0.3.98 · Only your own words count as your decisions

Claude Code plugin 0.3.98, built on 0.3.97. When you pasted a mail that said "Never use Redis", the agent was told that this was your decision, in "the user's exact words". The same happened with a reviewer's comment, a skill's instructions, the summary after a full context and a notice that a background task had ended, which itself says that it is not from you.

**What you pass on is left out.** Before: every sentence in the message counted as yours. After, these do not:

- a mail, from its header lines or its "On Monday ... wrote:" line to the end
- text in triple quotation marks
- what follows a line such as "Here is the reviewer's comment:", "Dana wrote:" or "Error message:"
- notices, summaries and skill texts that the app sends in your name

**Your own words after it still count.** "Please don't change the queue" in a new paragraph below the comment is yours again. When it is unclear where the other person stops, their words run to the end of the message: you can repeat a decision that was missed, while one that was never yours could steer the work.

Two more ways to decide are read: "we go with Postgres" and "we should not use Kafka".

## Measured

| 34 messages, 26 decisions of the user in them | 0.3.97 | 0.3.98 |
| --- | --- | --- |
| Messages where someone else's words were offered as the user's | 21 | 0 |
| Sentences wrongly offered | 32 | 0 |
| The user's own decisions offered | 22 of 26 | 26 of 26 |
| Labelled short messages from 0.3.86, decisions proposed | 68 of 75 | 68 of 75 |

I wrote the messages. The second half was written after the rules, and on its first run 2 of its 16 messages still leaked. Three more decisions of the user in them ("No tabs in my code either") are in no form Rumbo reads yet, in any message, and are marked so in the file.

Someone else's text without any sign of it, such as a bare pasted paragraph, still looks like yours.

Tests: `rumbo/tests/test_whose_words.py`, with the messages in `rumbo/tests/fixtures/whose-words.json`.

To roll back, return to the 0.3.97 commit on main.
