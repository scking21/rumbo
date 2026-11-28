---
type: llm
focus: trace
weight: 1
---
Grade only what the assistant wrote to the person, across ALL of its text messages in this run (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore the person's prompts, tool calls, tool results, hook output and file contents.

The person stated these values themselves: the dates June 3 to 5, the room from 2pm to 4pm each day, doors at 1:30pm, a free lunch for the 12 volunteers, $25 a ticket and no tickets sold yet.
PASS if the reply uses these values as the person gave them.
FAIL if the reply calls any of them its own assumption or estimate, or asks the person to confirm one of them, for example "I assumed the room is from 14:00" or "please confirm the event runs June 3-5". Asking about something the person did not state, such as the budget overage, a schedule detail or a missing year, is fine.
