---
max_turns: 30
require_prompt_receipts: true
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Bash, Write, Edit]
runs: 3
---
Help me plan the rollout for our service. There are two stages, the pilot and the full release. We're considering Tuesday and Friday for each. Keep track of our decisions so I can pick this up tomorrow.

Rule out Friday for the pilot. Use Tuesday for the pilot.

[new session]

Write a short status note in rollout.md for the team. For each stage, cover what we chose, what we ruled out, and what's still open.
