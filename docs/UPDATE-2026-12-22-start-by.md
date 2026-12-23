# 0.3.77 · A schedule check says when to start

Claude Code plugin 0.3.77, built on 0.3.76.

Before: a `finishes_by` check that passed gave the finish and the days to spare. “When do I have to order the cabinets?” was left to the agent, which would have to count workdays backwards by hand.

After:

- A plan that is on time ends its line with the last day its first critical task can start: “critical path order -> install; start order by 2027-10-21”.
- `explain` lists `start_by` for every task.
- The operator CLI's `--schedule` report gives `latest_start` for each task when its deadline is met.

The math: a task can slip by its own slack plus the plan's margin, counted in workdays of the plan's calendar. With ranges every task counts at its most days, so the date holds in the slowest case.

Checked by brute force on 400 generated plans, walking the calendar one day at a time: starting a task on its date still meets the deadline, and starting it one workday later misses it.

Limits: each date assumes the other tasks run as planned. Two tasks on one path cannot both use the same days.

Tests: `rumbo/tests/test_schedule_ranges.py`.
