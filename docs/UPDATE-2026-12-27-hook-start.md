# 0.3.85 · The hooks start faster

Claude Code plugin 0.3.85, built on 0.3.84. What the hooks check and say is unchanged.

**Before:** every prompt in a project with a record ran the prompt hook for about 80 ms, and about half of that was Python turning the plugin's regular expressions into the engine's code, again in every new process. Reading a prompt for decisions imported `capture.py`, which compiled all 25 of its patterns on import whether the prompt needed them or not. The no record nudge imported `tempfile` (with `shutil`, `random` and `weakref`) only to name the temp folder, and on a cloud computer the keep note imported `subprocess` and `tempfile` and ran git twice even when the keep was empty.

**After:**

- The hooks (`show`, `pre-write`, `stop-gate`) keep the engine code of the plugin's own lazy patterns in `scripts/__pycache__/rumbo-patterns.<build>.marshal`, beside the cached bytecode, and hand it straight to the engine on later runs. The file is named for the exact Python build, and Python's compiler still does any pattern the file lacks. Only patterns whose text is in the source are kept: one built from a quote or a value of a record is compiled as before and never written, so the file holds none of the user's words. A damaged, unreadable or unwritable file, PyPy, or a Python without `re._compiler` (3.11 on) or `sre_compile` (3.9 and 3.10) leaves Python's own path in place.
- `capture.py`'s patterns compile the first time they are used, as `record.py`'s have since 0.3.47.
- The temp folder is found as `tempfile.gettempdir()` finds it (the first of `TMPDIR`, `TEMP` and `TMP` that is set, else `/tmp`), without importing `tempfile` when that folder is usable; anything less plain, and Windows, still asks `tempfile`.
- `cloud.py` imports `subprocess` and `tempfile` only where it runs git or writes a file, and the keep note runs no git when the keep holds no records.

**Measured:** both trees side by side on one Linux cloud computer (Python 3.13), each hook run through its own `.sh` script with a JSON payload on stdin, as Claude Code runs it, 40 timed runs per case after 3 warm runs, the two trees taking turns so a busy moment hits both. Eight prompt kinds (a decision, a rejection, a deferral, a question, chat, a standing rule, "ok continue" and a long pasted plan), with the `workshop.json` fixture record and without a record, with and without the cloud keep. Every case printed the same output from both trees.

| Hook | 0.3.84 typical (p10 to p90) | 0.3.85 typical (p10 to p90) | Change |
| --- | --- | --- | --- |
| Prompt, with a record (8 kinds) | 80.2 ms (72.9 to 109.8) | 53.2 ms (47.7 to 69.1) | 34% less |
| Prompt, with a record, cloud keep (8 kinds) | 76.5 ms (72.4 to 108.5) | 51.2 ms (46.8 to 69.1) | 33% less |
| Prompt, no record (8 kinds) | 39.4 ms (36.9 to 53.1) | 38.7 ms (36.1 to 50.2) | 2% less |
| Stop gate, with a record | 80.8 ms (67.8 to 102.7) | 59.5 ms (50.1 to 71.7) | 26% less |
| Stop gate, no record | 61.1 ms (49.3 to 65.7) | 54.1 ms (41.9 to 57.9) | 12% less |
| File write, with a record | 88.9 ms (65.8 to 98.3) | 64.2 ms (51.4 to 68.9) | 28% less |
| File write, no record | 59.2 ms (43.9 to 64.8) | 52.3 ms (40.4 to 55.6) | 12% less |

"Typical" is the median of the cases' medians; the spread columns are the median of their 10th and 90th percentiles. Without a record, a prompt that looks like planning gains about 5 ms (the nudge no longer imports `tempfile`) and other prompts stay where they were, since Python's own start is most of their time. The first run after an install, which writes the file, took 73.8 ms against 0.3.84's 78.8 ms. The file is about 165 KB.

Every pattern kept during those runs compiled from the file to a pattern equal to the one Python builds (same text, flags, groups and engine code), checked on Python 3.9, 3.10, 3.11, 3.12 and 3.13.

Tests: `rumbo/tests/test_hook_startup.py`, `PromptHookStartupTests` and `PatternCacheTests` (capture.py compiles no pattern on import and its lazy patterns match as compiled ones; the temp folder equals `tempfile`'s for six settings; the nudge imports no `tempfile` and puts its marker in the temp folder; `cloud.py` loads neither module and an empty keep runs no git; a kept pattern equals Python's own and finds the same matches; a pattern built from a quote is not written; a damaged file or entry and an unwritable folder fall back to Python; past the limit the file keeps only that run's patterns; only the three hooks keep patterns, and each hook prints the same answer with and without the file).

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 scripts/run_tests.py
```

To roll back, return to the 0.3.84 commit on main. Deleting `scripts/__pycache__/rumbo-patterns.*.marshal` is always safe; the next hook run writes it again.
