# 0.3.71 · Check a whole schedule, and ask what a slip does to it

Claude Code plugin 0.3.71, built on 0.3.70.

Before: a record could hold one time window, one date pair or one budget. A chain of dependent tasks (a kitchen remodel: permit, demo, rough-in, cabinets, fabrication, counters) lived in the agent's head, so "what does fifteen days of fabrication do to the finish?" was answered by mental arithmetic. The engine's planning math (`rumbo/schedule.py`, critical path on a Monday to Friday calendar) existed, but only the operator CLI could reach it.

After:

- A `finishes_by` check holds `start`, `due`, `rule` (`before` or `by`, as the user said it), optional `days_off`, and `tasks` with `id`, `workdays`, optional `after` and `not_before`. The finish, margin and critical path come from `schedule.forecast`; `record.py` does no date arithmetic for it.
- Every `workdays` number and every date is read against the user's quoted words like a `before` date or a budget amount. One the user did not say shows as UNSOURCED with its task named ("fab workdays 15").
- Dates are full `YYYY-MM-DD`. An `MM-DD` date would borrow the `before` check's reference year, and the weekdays of a schedule depend on the year.
- A bad record is a `CHECK_BAD_VALUE` fault, not a traceback: a duplicate task id, an `after` that names no task, a cycle, a duration that is not a positive whole number. A missing engine file fails the check with `ENGINE_MISSING`.
- A finish past the user's date is a conflict like an over-budget total. It holds a write, blocks a stop, and shows in `show`, `check`, `explain` and `handoff` through the same failing-check path. A reply that names the slipped finish and the due date states it.
- The two-way date review of 0.3.70 covers `start` and `due`: a passing check whose quoted date reads month first or day first, and fails under the other reading, is held for review. A `finishes_by` check may replace a `before` check, and a reply that names the finish and the due date states the conflict only with a word that puts them in order, as for `before`.
- `slip --record PATH CHECK_ID --set task.workdays=N --set task.not_before=DATE` prints the base and the what-if finish, margin and critical path. It never writes the record, and labels the values as hypothetical.

Example, modelled on eval case 17 (start 2027-10-11, finish before 2027-11-20), computed by the engine. It is not case 17 itself: the chain adds a 1-day permit and 1-day templating and counters tasks that the case does not give, and the real case-17 quotes record a derived cabinet date that shows as UNSOURCED:

| Change | Finish | Margin (workdays) |
| --- | --- | --- |
| 10 days of fabrication | 2027-11-17 | +2 |
| 15 days of fabrication | 2027-11-24 | -3 |
| 15 days, cabinets 3 days early | 2027-11-24 | -3 |
| 15 days, 2027-11-11 off | 2027-11-25 | -4 |
| 15 days, 2027-11-11 and 2027-11-25 off | 2027-11-26 | -4 |

Measured on one machine, 41 runs each, median wall time of `record.py show`: 80 and 83 ms on 0.3.70 and 81 and 87 ms on this version for the workshop fixture (two rounds each, so the spread is the difference); 93 ms for a record with a 10-task `finishes_by` check, passing or failing. Loading the engine takes 14 ms in-process, and the forecast itself under 1 ms. The engine is loaded by file path on first use, so a record with no `finishes_by` check imports nothing new, and its output on the workshop fixture is byte-identical to 0.3.70 for `show`, `check`, `explain`, `validate`, `pre-write` and `stop-gate`. Plugin tests: 947 before, 992 after.

Limits:

- Monday to Friday only. A Sunday start or a six-day crew cannot be written.
- A duration is sourced when its number appears in the quoted words, as every number is. "6 weeks" does not source 30 workdays.
- Not measured: whether agents write `finishes_by` checks well in real sessions. The owner's live record held no checks when this was designed.
- If the engine cannot be loaded the check fails, so the write hold and the Stop gate name it until the check is replaced.

Tests: `rumbo/tests/test_finishes_by.py`.
