# 0.3.74 · Check a schedule whose durations are ranges

Claude Code plugin 0.3.74, built on 0.3.73.

Before: a `finishes_by` task took one whole number. People say "3 to 5 days", "six weeks" and "they work Saturdays". The agent had to pick one number from the range, which hid the case where the plan is late; "six weeks" was UNSOURCED as 30 workdays; and a six day crew could not be written.

After:

- `workdays` can be `[3, 5]`. The check gives the earliest and the latest finish and passes only when the latest is on time.
- When the latest is late and the earliest is not, the line says what has to go short: "on time if, for example, demo takes 3 instead of 5".
- `workweek` is 5, 6 or 7. The operator CLI's `--schedule` file and its timeline take it too.
- "6 weeks" sources 30 workdays, or 36 in a six day week. It no longer sources 6 workdays, as any number of the quote did before.
- `slip --set task.workdays=4-7` tries a range.

The math: a task that takes longer never makes the whole project finish earlier, so every task at its most gives the latest finish and every task at its fewest the earliest. Both are exact, with no probabilities. The days to save come from the engine's own [minimum reduction](COMPRESSION.md), which takes the ranges as its limits, so no other choice in the ranges is on time with fewer days saved.

Checked by brute force: for 400 generated plans, every combination of lengths is walked through the calendar one day at a time, and the finishes, the verdict and the number of days saved are compared.

Measured on 3,507 generated plans with at least one range: picking the middle of each range passed 345 plans (10%) that a length inside the ranges makes late. The plans are synthetic, so the share is not a rate for real ones. A check with 40 ranged tasks takes 1.1 ms, and one with 200 takes 6 ms.

Limits: the ranges are independent, so the latest finish assumes every task runs long together. The latest finish is not the likely one. Nothing here says how probable a finish is.

Tests: `rumbo/tests/test_schedule_ranges.py`.
