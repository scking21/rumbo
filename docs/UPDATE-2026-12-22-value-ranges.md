# 0.3.76 · Budgets and time windows take ranges

Claude Code plugin 0.3.76, built on 0.3.75. Version 0.3.74 did this for schedules.

Before: “$45 to $60 a head for 40 to 50 guests” and “30 to 45 minutes” had to be written as one number each. The agent picked one, and a check could pass on a middle value while the top of the user's own range broke the cap.

After:

- A plain amount, a `unit`, a `quantity` and an entry of `segments_min` can be `[lowest, highest]`. The check passes only when the highest case fits, and its line gives both ends.
- A failure says what has to stay down: “within it if the ranges come to 16000 or less (they run from 14450 to 17040)”, or “over even with every range at its lowest”.
- The unit written once counts for both ends: “1 to 2 hours” sources 60 and 120 minutes, “$6 to 7.5k” sources 6000 and 7500.
- `explain` adds the lowest total, or the shortest length and the earliest finish.

The math: a total of products of nonnegative numbers grows with each of them, so all ranges at their highest give the largest total and all at their lowest the smallest. Both are exact, and nothing is assumed about how likely either is.

Checked on 800 generated budgets and windows against every combination of whole numbers in the ranges.

Limits: the ranges count as independent, so the highest total assumes all of them come out high. A cap cannot be a range. Existing records and their output do not change.

Tests: `rumbo/tests/test_value_ranges.py`.
