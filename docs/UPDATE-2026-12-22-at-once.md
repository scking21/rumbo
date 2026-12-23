# 0.3.78 · A schedule check knows how many tasks can run at once

Claude Code plugin 0.3.78, built on 0.3.77.

Before: a `finishes_by` check let every task run beside the others unless one waited for another. Painting for 6 days, a floor for 8 and trim for 5 days after the paint passed for October 29. A person doing it alone finishes on November 4.

After:

- `"at_once": 1` says that one task runs at a time; any number from 1 to 100 works. Left out, nothing changes.
- The line names the limit, as in “critical path with 1 at once”, and it needs no quote: a limit can only make a plan later, never let one pass.
- `explain` lists the order of the tasks, and the finish, critical path, `start_by` and `on_time_if` are for that order. When only another order can be on time, the line says so and `on_time_order` lists it.
- `slip --set at_once=2` answers “what if I get a second person?” without writing anything.

The math: the engine's `--slots` forecast finds the order and a finish that no order can beat. Each task then also waits for the one before it in its slot, so the ranges, the dates and the savings use the same calculation as before. Lengths inside the ranges keep that order on time when the slowest case is.

Checked by brute force on 250 generated plans of up to 5 tasks, trying every set of tasks to start on every workday: the finish is the earliest there is, for the longest and for the shortest lengths, and a plan called late is late in every order. On 3,000 generated plans of 9 to 15 tasks the order was proved best in 2,820. In the others it is at most 3 workdays above the bound, and a check that is late then says that another order might be on time. 200 tasks take under 0.1 seconds.

Limits: a slot takes any task, so “the electrician can only do the wiring” is not covered; give that task its own `not_before` or `after`.

Also fixed: a work week counts as said only by a phrase that states it (“they work Saturdays”), not by any mention of Saturdays, and the line names a week longer than Monday to Friday, because the words do not show whose week it is; “1.5 weeks” no longer sources 25 days; and “$500 to $2k” starts at $500, not $500,000.

Tests: `rumbo/tests/test_at_once.py`, `test_schedule_ranges.py`, `test_value_ranges.py`.
