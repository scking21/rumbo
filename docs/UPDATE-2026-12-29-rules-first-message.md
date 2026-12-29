# 0.3.88 · The first message's rules reach the record

Claude Code plugin 0.3.88, built on 0.3.87. The message that sets the rules usually comes before there is a record, and proposals were only made once a record existed. So the rules of the opening brief were the ones never proposed.

**A brief that lists rules asks for a record.** Before: the prompt hook suggested a record only for messages with times, dates, money or planning words, so a coding brief with eight rules got nothing. After: a message with three or more items under a heading such as "Rules:" or "Constraints:" gets the suggestion too, once per session. A list of bugs, questions or notes does not. Such a message only gets the suggestion: it does not count toward the held write or the Stop gate's block, which stay with planning work.

**Starting the record lists what was already decided.** Before: `init` saved the goal and nothing else, and the agent had to go back and copy each rule. After: the suggested command carries the path of this session's transcript, and `init --transcript` prints the newest 20 decisions in the user's messages so far as proposals. One `add --from` records them in the user's exact words. A transcript that is missing or unreadable adds nothing, and the record is still created.

## Measured

| | 0.3.87 | 0.3.88 |
| --- | --- | --- |
| Rule briefs that get the suggestion to start a record, of the 4 held out briefs that list rules | 0 of 4 | 4 of 4 |
| All 7 sample briefs | 2 of 7 | 7 of 7 |
| User turns of eval cases 01 to 27 that newly get the suggestion | | 0 of 272 lines |
| Rule lines proposed right after `init`, 5 briefs | 0 of 23 | 23 of 23 |
| Prompt hook without a record, plain message | 32 ms | 32 ms |
| Prompt hook without a record, message with a list of rules | 31 ms | 48 ms |

The same author wrote the briefs and the rules. The 48 ms are paid by messages with a list until the record exists.

Tests: `rumbo/tests/test_init_transcript.py`.

To roll back, return to the 0.3.87 commit on main. The record format is unchanged.
