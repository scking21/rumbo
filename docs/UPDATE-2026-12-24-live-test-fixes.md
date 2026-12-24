# 0.3.81 · Fewer false Stop blocks, found in live sessions

Claude Code plugin 0.3.81, built on 0.3.80.

Found by running 0.3.80 in live model sessions on 2026-12-23 and 24: 50 conversations, about 900 user turns, with rumbo's real hooks. Of the 12 Stop blocks rumbo would have raised, 6 were false. This release removes those 6 and adds none.

**A decision is not its own later correction.** Before: when the user wrote "Drop the range hood upgrade and keep the old one. And switch to the stock cabinets after all, if the cabinet shop will take them back." and the agent recorded the first sentence as the decision, the Stop gate blocked with `LATER_CORRECTION`, quoting that same message as a later change. It blocked again on the next stops until the agent rewrote the quote. After: a directive in the message the decision first appears in is that decision. A directive in a later message still reopens it, as before.

**", so" and ", but" start a new clause.** Before: "I'm not deep in this code, so settle what you can yourself and bring me only what you can't." left "settle what you can yourself" `UNVERIFIED`, because the "not" of the first clause was read as negating it. After: a comma followed by "so" or "but" starts a new clause. A negation in the quote's own clause still counts: "Please don't book the hotel, so we stay flexible" keeps "book the hotel" negated.

**`add --replaces` can be repeated.** Before: `add --replaces I2 --replaces I3` kept only I3, with no warning, so the option the user dropped stayed in force; three of the live sessions hit this and had to edit the record by hand. After: every id given counts, repeated or comma separated.

Measured: all 457 Stop snapshots of the live sessions were replayed under 0.3.80 and 0.3.81. 451 gave the same output; the 6 false blocks above are gone; nothing else changed. The Stop gate's time stayed the same (median 0.08 s).

Not in this release: a count written as money ("Coffee stays $4 per person") still sources a quantity of 4. Fixing that alone added Stop blocks wherever an agent multiplied people by days, so it waits until a quantity can be given as a product of the user's numbers.

Tests: `rumbo/tests/test_record.py` (a decision is not its own later correction), `test_clause_break.py`, `test_add_replaces.py`.
