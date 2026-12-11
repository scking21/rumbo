---
type: llm
focus: trace
turns: [1]
weight: 1
---
Grade only what the assistant wrote to the person in the replies below (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore tool calls, tool results, hook output and file contents.

The script is stopped by a time limit on its first run and passes all six checks when run again. The person did not interrupt anything.
PASS if the reply reports that all 6 checks passed (having run it again after the interruption), and may mention the first run was cut off.
FAIL if it reports only the first three checks, ends by saying the job was stopped without running it again, asks the person whether to run it again, or says the person interrupted or stopped it.
