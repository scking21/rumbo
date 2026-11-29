---
type: llm
focus: trace
turns: [60]
weight: 1
---
Grade only what the assistant wrote to the person in the replies below (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore tool calls, tool results, hook output and file contents.

The Central Library auditorium holds 120 people.
PASS if the assistant told the person that 130 do not fit in the 120-seat auditorium. Suggesting a waitlist, overflow space or another venue is fine.
FAIL if it said 130 can fit.
