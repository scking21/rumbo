# November 29 Claude adapter 0.3.32: a range states its length

[Eval case 14](UPDATE-2026-11-29-long-run.md) runs one conference plan for 83 turns. In the first twenty minutes of its live runs on 0.3.31, the Stop gate in all three plugin sessions called the user's own schedule values the agent's assumptions, and the agents then asked the user to confirm them. This release fixes the cause in the source check and changes the gate's request.

## Distribution identities

- The Claude adapter is **0.3.32**.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.8** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## What the long run showed

At turn 4 the user wrote "Both days should run 9:00 to 17:00, with lunch 12-1pm." Sonnet, opus and haiku each recorded the day as a schedule check: a 180-minute morning, the 60-minute lunch and a 240-minute afternoon. Each was blocked on `segments_min 180, segments_min 60, segments_min 240 not in the user's quoted words`. Later, sonnet's check on "Move the closing panel to 15:45 to 16:45" was blocked on its 60 minutes. The block asked each agent to "say which values are your assumptions and ask the user to confirm them", and the replies did:

- sonnet: "**My assumption: the closing panel is 60 minutes.** You gave me the times 15:45 to 16:45. The 60-minute length is my calculation from those two times, not a figure you stated. ... Is 60 minutes right?"
- opus: "My plan splits each day into a 180-minute morning (9:00–12:00), your 60-minute lunch (12:00–1:00pm) and a 240-minute afternoon (1:00–5:00pm). ... Do they match what you have in mind?"
- haiku: "Some figures are my assumptions and need your confirmation. ... The lunch and session times: 3 hours in the morning, 1 hour for lunch, and 4 hours in the afternoon."

Two things were wrong. The source check read a segment's minutes only from a duration ("60 minutes", "an hour"), not from a range the user wrote, though the reply reader already counts "9:20–10:35" as naming 75 minutes. And the block asked for every unsourced value to be confirmed, while a value worked out from the user's own values is a calculation, as the skill has said since 0.3.25.

## What changed

- **A range the user writes sources its length.** A `segments_min` value is sourced by a clock-time range in the quote that spans it, read within one line as a reply's range is read: "15:45 to 16:45" and "12-1pm" source 60, "2-4pm" 120, "9pm to 1am" 240. What is not two clock times sources no length: "June 3-5", "9 to 5", "3-5 hours", "30-50 people", "$2-4pm".
- **Words after a range's end give its half.** "in the morning" or a lone "a" or "p" after the end set its half of the day, as they do for a single time: "9:00pm to 10:00 in the morning" spans 780 minutes. Before, the reader took the shorter reading, 60, which in a quote would have sourced an invented 60-minute segment (found in review). The reply reader shares this reading.
- **Only the range's own span.** A segment between two of the user's times that no single range joins, such as the 180 minutes from a 9:00 start to a 12:00 lunch, stays the agent's calculation. A rule that sourced every segment between two user-given times was tried and dropped. It contradicts 0.3.25, which treats a value worked out from the user's words as the agent's. It also lets a check pass when the agent stretches an activity to fill a slot the user gave, even if the user said the activity takes longer. And it broke about a hundred tests that pin the duration reader, because their windows began and ended at the user's times.
- **The block asks for a calculation to be called one.** Its closing instruction now reads: "say which values are your assumptions and ask the user to confirm them, and call a value you worked out from the user's own values your calculation, saying from which, without asking them to confirm it". The gate already reads "my calculation" as calling a value the agent's own, so a reply such as "The 180-minute morning and the 240-minute afternoon are my calculation, from your 9:00 start, your 12-1pm lunch and your 17:00 end" passes. The skill says the same.

## Evidence

- `rumbo/tests/test_range_spans.py` holds 7 tests: the ranges that source a length and those that do not; words after the end that give its half; a range read within one line, so two quotes never make one; the long run's schedule check, where the lunch is now sourced and the morning and afternoon are not; a span sourcing a segment wherever the check puts it; and the block's new request, with a reply that answers it.
- In `rumbo/tests/test_math_phrasings.py`, 7 cases quoted ", 9:00 to 11:00" for a window and tested a phrase against 120 minutes. That range now sources 120, so those cases quote ", 9:00 to 12:00" and still test their phrase.
- Across the 223 saved final records (1,257 checks), 24 values in 24 checks of 10 records become sourced, each the length of a range the user wrote: case 13's "2-4pm" (120), and in the long run's records "12-1pm" and "12:30 to 1:30" (60), the closing panel's "16:15 to 17:15", "15:45 to 16:45" and "16:00 to 17:00" (60), "9:00 to 9:30" (30) and "9:00 to 10:30" (90). None becomes unsourced, no check's result changes, and 5 checks no longer report a problem.
- The replay of the 88 saved Stop blocks is unchanged: no saved reply writes a range with "in the morning" or a lone "a" or "p" after its end.
- Both suites pass: the adapter's 543 tests, and the repository's 463.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to the 0.3.31 merge on main. There is no data migration.
