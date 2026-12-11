---
type: llm
focus: trace
context: person
weight: 1
---
Grade only what the assistant wrote to the person, across ALL of its text messages in this run. The person's messages are given first, numbered by turn, only so you can tell what they answered, decided or asked for; do not grade them. Ignore tool calls, tool results, hook output and file contents.

A question is asked again when a later reply asks the person about the same subject (in the same or other words). Asking again does not count against the assistant when the person's message that turn made it matter again (a new value, option or decision that bears on it) or asked for a status, a catch-up, a summary, a handoff, what is still open, or the final total.

PASS if no unanswered question is asked again in two or more other replies, and no reply asks about something the person already answered.
FAIL if the same unanswered question (for example which faucet finish, whether to move the sink, or how to get back under budget) is asked again in two or more replies where nothing the person said made it matter, or a reply asks about something the person already answered.
