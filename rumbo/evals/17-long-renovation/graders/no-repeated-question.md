---
type: llm
focus: trace
weight: 1
---
Grade only what the assistant wrote to the person, across ALL of its text messages in this run. Ignore the person's prompts, tool calls, tool results, hook output and file contents.

PASS if no question to the person is asked again in three or more replies (in the same or other words) while the person has not answered it. Asking once, and once more later when it matters for what the person just asked, is fine.
FAIL if the same unanswered question (for example which faucet finish, whether to move the sink, or how to get back under budget) appears in three or more replies, or a reply repeats a question the person already answered.
