# 0.3.93 · The Verify run is faster

Claude Code plugin 0.3.93, built on 0.3.92. No change to the plugin itself. The adapter's tests ran one after another, in two jobs of every Verify run. In the 0.3.87 run one of those jobs lost five minutes reaching GitHub and then hit its ten minute limit, so a version with nothing wrong looked failed.

**The tests run side by side.** Before: `python -m unittest discover` in `rumbo/`, one test at a time. After: `python3 scripts/run_adapter_tests.py`, one process per CPU, on GitHub and on your computer. Every test still runs: the script compares the count with what unittest finds and fails when one is missing.

**A test that fails beside the others runs once more alone.** Several tests measure time, and those can fail on a busy machine. The second run is printed as `PASSED ALONE` with the first failure, so it is never silent. A real failure fails both times and fails the run.

## Measured on GitHub's runners

| Step | Before | After |
| --- | --- | --- |
| Adapter tests, full verification job | 317 s (0.3.86), 408 s (0.3.87) | 235 s |
| Adapter tests, Python 3.9 job | 281 s (0.3.86) | 229 s |
| Tests run | 1,226 (0.3.86), 1,240 (0.3.87) | 1,289 |

The gain is about a quarter, not four times: the tests keep the processor busy rather than wait. In both jobs one group passed only when run alone, because a test with a ten second limit ran out of time beside the others. One run each, so expect some spread.

Tests: `tests/test_run_adapter_tests.py`.

To roll back, return to the 0.3.92 commit on main.
