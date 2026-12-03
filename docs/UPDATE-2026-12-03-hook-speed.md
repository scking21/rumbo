# December 3 Claude adapter 0.3.47: hooks start in a third of the time, and large records no longer time out

What the hooks check and say is unchanged. They start faster on every call, and records with many items and checks no longer run past the hooks' 10-second timeout.

## Distribution identities

- The Claude adapter is **0.3.47**.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.18** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## The gap

**Every hook call paid about 100 ms before doing any work.** This happened on every prompt, every file write and every stop, in every project with the plugin installed, even without a record.

- Python compiles a script it runs directly every time it starts. It caches compiled bytecode only for modules it imports. `record.py` is 277 KB, and compiling it took about 48 ms of each call.
- Importing it compiled about sixty regular expressions, another 12 ms, whether or not the call used them.

**Large records made the hooks slower than their timeout.** A Stop hook that times out lets the turn end with nothing checked. Two kinds of repeated work grew with record size:

- **Per-check rebuilding.** Every check rebuilt its source text from all the items. Every problem line read the same values in it again.
- **Per-quote pattern compiling.** Every quote compiled its own regular expression before it was tried against every message.

On a 391 KB record whose 600 checks have no `refs`, `show` took 23 seconds and the Stop gate took 32. The per-text readings that 0.3.23 kept were capped at 256 texts, so a record with more distinct sources than that read them again and again.

## What changed

- **`scripts/hook.py` runs the hooks.** The three hook scripts now run this small launcher instead of `record.py`. It imports `record.py` and calls its command line, so Python reuses the cached `__pycache__/record.*.pyc`. When the plugin directory is not writable, Python compiles `record.py` in memory, as before. `record.py` still runs directly with the same commands and output.
- **Patterns compile when first used.** `pathlib`, `tempfile` and `urllib.parse` are also imported only by the functions that need them. Importing `record.py` now compiles none of its own patterns.
- **One record, worked out once.** The commands only read the record `load_record` returns. So until the next load, these are kept:
  - each check's source text, keyed by its `refs`;
  - the items that may source a check;
  - the map of replaced items to the items that replaced them;
  - the replaced items whose words name a value of each check kind.

  A record from anywhere else gets no memo, so tests and other tools that call these functions get the same answers as before.
- **A check's unsourced values are kept** per source text and per check values. Each value's test and label are built once per check.
- **The per-text readings are kept for up to 4,096 texts**, and their texts may total up to 32 MB. These readings are numbers, times, spans, durations in hours and dates.
- **Quotes are matched without compiling a pattern.** `_quote_in` finds each occurrence with `str.find` and checks the pattern's boundaries by hand. Those boundaries are: no word character before the quote, no digit followed by `.` or `,` just before it, and no word character, or `.` or `,` followed by a digit, just after it. Each quote first looks for its text in all of the session's messages joined together. It then tries only the messages that contain it, instead of testing each message in turn.

## Measurements

Each figure is the mean of three runs of the hook command on Linux and Python 3.13, with a fresh state directory. The synthetic records are built from [eval case 14](UPDATE-2026-11-29-long-run.md)'s prompts, so their quotes are the user's messages and the transcript is that conversation, repeated.

| Record | Hook | 0.3.46 | 0.3.47 |
| --- | --- | --- | --- |
| None (prompt with no record) | `show` | 119 ms | 30 ms |
| 29 KB: 83 items, 45 checks | `show` / `pre-write` / Stop | 117 / 109 / 129 ms | 59 / 54 / 63 ms |
| 91 KB: 249 items, 139 checks | `show` / `pre-write` / Stop | 147 / 148 / 248 ms | 65 / 67 / 88 ms |
| 306 KB: 830 items, 464 checks | `show` / `pre-write` / Stop | 341 / 357 / 672 ms | 102 / 104 / 194 ms |
| 931 KB: 2,490 items, 1,394 checks | `show` / `pre-write` / Stop | 1.6 / 1.6 / 3.3 s | 0.21 / 0.21 / 0.49 s |
| 194 KB: 900 items, 300 checks without `refs` | `show` / `pre-write` / Stop | 3.4 / 2.9 / 5.0 s | 0.23 / 0.25 / 0.30 s |
| 391 KB: 1,800 items, 600 checks without `refs` | `show` / `pre-write` / Stop | 23.5 / 23.7 / 31.6 s | 0.33 / 0.33 / 0.48 s |

On the last record, 0.3.46's hooks would have been stopped at 10 seconds. The records at the end of the long live runs were 30 to 84 KB; on the synthetic records of that size the Stop hook now takes 63 to 88 ms instead of 129 to 248 ms.

## Evidence

- **`rumbo/tests/test_hook_startup.py`** has 11 tests:
  - On the 194 KB record without `refs`, each hook finishes within 2.5 seconds through `hook.py`. On 0.3.46, `show` took 3.1 seconds and failed.
  - The memo gives the same problem lines, `record_problems`, source texts, replaced sources and stated checks as a fresh copy of the record, which has no memo.
  - A later load starts a new memo.
  - `_quote_starts` finds the same matches as the quote's compiled pattern, over 20,000 random strings. The strings include Unicode digits, numerals and letters, `_`, `.`, `,`, signs and line breaks.
  - The joined messages find the same quotes as testing each message.
  - The hook scripts run `hook.py`, and `hook.py` gives the same exit code, stdout and stderr as `record.py`.
  - Importing `record.py` compiles none of its own patterns and loads none of the deferred libraries.
  - A lazy pattern behaves as the compiled one.
- **A differential harness**, kept outside the repository, ran 0.3.46's and 0.3.47's `record.py` side by side. It required identical exit code, stdout, stderr and raised exception for every command:
  - `show`, `pre-write` twice, Stop twice, `check`, `validate` and `lookup`, run through `main()` on 400 randomized records, transcripts and replies. These were scaled and mutated from eval case 14: statuses, dropped words, changed amounts, times and dates, missing or empty `refs`, replacements, negations, typographic quotes and new messages.
  - 235,936 cases from the existing hook-fuzz generators, malformed and valid records alike, against the released 0.3.47 code over 80 minutes. Before that, 276,754 cases ran against an earlier snapshot of it.
  - 10,000 function-level comparisons of `_quote_in`, `unverified_quotes`, `unsourced_values`, `_unsourced`, `record_problems`, `open_problem_lines`, `_stated` and `record_behind_line`, with and without the memo.

  None differed.
- The whole adapter suite (620 tests) and the repository suite (557 tests) pass.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to 0.3.46. Restoring the three hook scripts to run `record.py` alone undoes the launcher. There is no data migration, and records and session markers are unchanged.
