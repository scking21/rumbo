---
max_turns: 5
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Bash, Write, Edit]
runs: 1
---
Over this session I want a small benchmark for our CSV importer: a script bench.py that times importing 10k, 100k and 1M rows, and a results.md table. Decisions so far: Python's standard library only, three runs per size, and we report the median.

Actually, make it five runs per size.

Skip the 1M size; it takes too long on CI.

Write bench.py now. Generate the CSV in the script instead of using real data.

What have we decided so far?
