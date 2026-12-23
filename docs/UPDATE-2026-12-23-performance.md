# 0.3.80 · A faster Stop hook, faster record writes, better plans and forecasts

Claude Code plugin 0.3.80, built on 0.3.79. The engine modules `core.py`, `capacity.py`, `schedule.py`, `compression.py` and `registry.py` change with it; the engine and Codex version numbers stay as they are, as in 0.3.73 to 0.3.79.

Every change was built on 0.3.79, checked against the old code or a brute force answer, and timed before and after on a shared 4 CPU Linux machine with Python 3.13. Times on a laptop will differ; the ratios are the point.

## Stop hook

Before: on a long or resumed session the Stop hook rescanned every user message for every quote. A session with 3,200 quotes and 9,600 messages took 14 seconds, and a resumed session 22 seconds. Claude Code ends a hook after 10 seconds, and a hook that is ended lets the turn stop unchecked.

After: one pass builds a word index over the messages and the correction tables, and each quote is looked up in it. The hook also keeps its own 7 second budget. When the budget runs out during the transcript check it blocks with what it found so far and `TRANSCRIPT_CHECK_UNFINISHED`; before that, it blocks with `GATE_TIME_BUDGET`. File writes are never cut off. `RUMBO_STOP_BUDGET` sets another number of seconds, for tests. Where interval timers do not exist (Windows) or the hook is not on the main thread, there is no budget and the hook works as before.

| Session | Before (median) | After (median) |
| --- | --- | --- |
| 3,200 quotes, 9,600 messages | 14.07 s | 1.82 s |
| Resumed session | 21.93 s | 0.54 s |
| Many later corrections | 6.73 s | 0.51 s |
| Typical session | 0.27 s | 0.21 s |

The output was the same as 0.3.79 in all 8,010 whole hook runs compared, except where the budget fired. Limit: one slow correction pattern is still slow; the budget turns it into a block at about 7 seconds instead of a cutoff, and a run that would have passed between 7 and 10 seconds now blocks.

## Record writes

Before: each write replayed the whole event chain. After: replay starts from a checked point. Writes took 33.7 ms before and 11.8 ms after at 1,000 events, and 179.9 ms before and 50.0 ms after at 9,990 events. 12,040 replayed records matched the old replay exactly, and a changed event is still caught.

## Planner

The planner now solves independent tasks exactly, tries local moves, and searches with memory under a fixed node budget, with a better lower bound. On 400 test plans it proves the best order for 396 instead of 346, finds a shorter plan for 38, and leaves 2 deadlines unresolved instead of 23. Median time is unchanged; the slowest case rose from 6 ms to 199 ms, and with deadline options from 40 ms to 442 ms. 16,000 checks against a brute force answer found no error.

## Summary and lookup

`show` picks the rows that fit its 1,500 characters by how much each adds, and when rows do not fit it lists their ids on one line, `Not shown (lookup --item ID): ...`. On the test record with no prompt, 72 of 180 decisions are on screen instead of 64, and 131 can be reached by id instead of 64. All 12 problem lines now fit, up from 9.

`lookup` ranks with BM25. On the lookup test set the right decision comes first for 31 of 44 questions instead of 23.

## Report statistics

`record.py report` and `scripts/eval_summary.py` give each rate a Wilson interval with the session as the unit, and label checks are drawn evenly across kinds, which removes a 0.144 bias. `scripts/eval_stats.py` adds `--compare A B [--k N]`: an exact paired test and pass@k. An early stop rule is included only as a guard; with 2 or 3 runs per case it rarely decides.

## Forecasts, compression and budgets (opt in)

These appear only when their new input is given, so existing output is unchanged.

- Schedule `"uncertainty": {"spread": 0.5, "shared": 0.3}` adds a likely date (P50), a safe date (P80) and the chance of meeting the deadline. On 93 cases it was within 1 workday and 0.008 of a 100,000 run simulation.
- `cost_per_workday` in a compression adds the cheapest way to meet the deadline and the price of one workday sooner or later. 3,000 random networks matched brute force.
- `explain` on a `within_budget` check adds the quantities that fit together and the fewest lines to drop. 2,224 frontiers and 2,982 failing budgets matched brute force. Limit: with 3 or more cheap priced lines the list is cut at 20 and can lean to one line.

Tests: `rumbo/tests/test_stop_budget.py`, `test_budget_joint.py`, `test_activity_log.py`, `test_intent_summary.py`, `test_intent_lookup.py`; `tests/test_schedule_uncertainty.py`, `test_schedule_compression_costs.py`, `test_eval_stats.py`, `test_capacity.py`.
