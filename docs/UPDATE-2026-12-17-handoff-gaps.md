# 0.3.70 · Say what a handoff did not measure

Claude Code plugin 0.3.70, built on 0.3.69.

Before: a handoff could report COMPLETE in three ways that hid how it got there. Each was a live run on 0.3.68.

- An outcome recorded as verified with the evidence "I wrote it", and no check or artifact behind it, handed off COMPLETE.
- Lines of $60 and $39.50 under a $100 cap passed with 50 cents to spare, and the handoff said nothing about the margin.
- The quote "The parts arrive 4/3 and the deadline is 3/12" was recorded as March 4 before December 3, which passes. Read the other way, April 3 is after March 12 and fails. The handoff reported COMPLETE.

After:

- `handoff` lists such outcomes in `unmeasured_outcomes` with a note to tell the user which results were not checked. They stay verified, since some acceptance has nothing to measure, so the status does not change.
- Every passing required check carries its `margin`. A budget within 1% of its cap, a window with 5 minutes or less to spare, or dates a day apart or less add `thin_margin` and a line in `thin_margins` that says how close it is. A thin margin is a warning, never a failure.
- A passing date check whose quoted dates can be read month first or day first, and fails under another reading, goes to `review`. The outcome becomes runnable with the next action "Ask the user which reading of the quoted dates they mean", and `explain` shows every reading. Written months ("March 4") and days above 12 have one reading and change nothing.

Why: in game theory terms, a handoff is a signal from the agent to the user. A signal is informative only when it separates the cases the user cares about. COMPLETE used to pool measured passes with unmeasured ones, comfortable passes with thin ones, and a date reading with its untested twin. These fields separate them without changing what counts as done.

Tests: `rumbo/tests/test_handoff_gaps.py`.
