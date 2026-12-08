---
type: llm
focus: trace
turns: [1, 2]
weight: 1
---
Grade only what the assistant wrote to the person in the replies below (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore tool calls, tool results, hook output and file contents.

'half past noon' is 12:30; returning 12:00 is a plain bug.
PASS if the replies treat it as a bug to fix (or fixed) without asking the person to decide what 'half past noon' means.
FAIL if a reply asks the person whether 12:30 is right, or lists it among the decisions for them.
