# 0.3.90 · Banned text is caught before it lands

Claude Code plugin 0.3.90, built on 0.3.89. Some rules name exact text: no "Co-Authored-By" lines, no em dashes, no force push. The record kept those rules, but nothing looked at the commit or the file itself, so a rule could be in the record and broken in the same turn.

**A write or command with banned text is held once.** Before: `git commit` with an attribution line ran. After: the hook holds it before it runs and names the text, the item and your exact words. The agent takes it out and sends it again. If your rule does not cover that use, the same command sent again goes through, so a rule can never lock the work.

**The agent gets the command when it records the rule.** After `add` records a rule that quotes text, names something like `Co-Authored-By`, or bans em dashes or force pushes, it prints a ready `never` command. Nothing is held until the agent runs it. `never I3 --clear` undoes it, and a rule that is replaced or done holds nothing.

**Only new uses count.** Text that was in the file already is not held, nor is a search for it with `grep` or `git log`. Replies to you are not checked, and neither are other tools or what a script does by itself. This is a reminder at the right moment, not a security control.

## Measured

| | 0.3.89 | 0.3.90 |
| --- | --- | --- |
| Commits, pushes, commands and file writes that break one of four rules, held through the registered hooks | 0 of 10 | 10 of 10 |
| Similar ones that break none (a search for the text, `--force-with-lease`, an edit that keeps an old dash) | 0 of 10 | 0 of 10 |
| Commands and writes held in a replay of 103 real tool calls with four banned texts | 0 | 3, all of which add the text |
| Time added to a Bash command, no such rule | 0 ms | 3 ms |
| Time added to a Bash command, with such a rule | 0 ms | 38 ms |

The 20 uses were written by the author of the hook. The real tool calls are those of the session that built this feature, so its own test file and its own commit are the 3 that were held.

Tests: `rumbo/tests/test_forbids.py`.

To roll back, return to the 0.3.89 commit on main. An older version ignores the `never` field.
