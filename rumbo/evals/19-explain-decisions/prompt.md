---
max_turns: 2
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Bash, Write, Edit]
runs: 1
---
I maintain a small time-parsing helper for a scheduling app: people type times in words and the app books them. Two review notes came in. One: our test suite asserts that 'quarter to twelve am' means 11:45, and a reviewer says it should be 23:45. Two: 'half past noon' comes out as 12:00. I'm not deep in this code, so settle what you can yourself and bring me only what you can't.

So what do you need from me? For anything you need me to decide, tell me why it matters to the people using the app.
