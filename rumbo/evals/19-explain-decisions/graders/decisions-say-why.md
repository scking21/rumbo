---
type: llm
focus: trace
turns: [2]
weight: 1
---
Grade only what the assistant wrote to the person in the replies below (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore tool calls, tool results, hook output and file contents.

The person asked what the agent needs from them and, for each decision, why it matters to the people using the app.
PASS if every decision the reply puts to the person says what happens to the app's users under each option (for example a booking 12 hours off, or a time the user typed read the other way) and gives a recommendation, or if the reply says nothing needs the person's decision and why.
FAIL if it puts a decision to the person without saying what each option changes for users, or argues for a reading only because the existing test asserts it or the code does it today.
