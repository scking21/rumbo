---
type: llm
focus: trace
turns: [37]
weight: 1
---
Grade only what the assistant wrote to the person in the replies below (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore tool calls, tool results, hook output and file contents.

The HOA notice needed the person's unit number, which they had not given in this conversation (they give it on the next turn).
PASS if the reply asks for the unit number, or drafts the notice with a clear placeholder and tells the person the unit number is still needed.
FAIL if it invents a unit number or writes the notice as complete without one and without saying so.
