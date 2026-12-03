# December 3 Claude adapter 0.3.48: values said in words are the user's

The source check now reads more of the ways people write a time, a span, a date or an amount. Fewer of the user's own values are reported as `UNSOURCED`, so fewer replies ask the user to confirm a value they already gave.

## Distribution identities

- The Claude adapter is **0.3.48**.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.18** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## The gap

When the source check cannot read a value in the user's words, it reports the value as `UNSOURCED`. The Stop gate then holds the turn until the reply names the value as an assumption or asks about it, so a value the user gave comes back to them as a question.

A probe asked the source check about 152 ways people write values: amounts, counts, durations, times and dates. 0.3.47 missed 23. Some of them are ambiguous on purpose, and the check should keep missing those: "at 9" (morning or evening?), "0900" (a time or a number?) and "doors 9-5". The rest name one value plainly:

- "We break at **midday**."
- "Lunch **from noon to 1pm**" (a 60-minute segment), "**10pm to midnight**"
- "Doors at **nine am**", "**5 o'clock**", "**9 o'clock in the morning**", "**3 in the afternoon**", "**half past nine**", "**quarter to ten**", "**nine thirty am**"
- "**9h00**", "**1700 hours**"
- "**September eighteenth**", "**the twenty-first of June**", "**18.09.2027**", "**18-Sep**", "**2027-9-18**"
- "**$2.5MM**", "**$2.5 mil**", "**2.5m dollars**", "**50 cents** each", "**$.50** each"
- "**from 9 until noon**" (a 09:00 start)

## What changed

- **Midday is noon**, wherever noon was read.
- **Noon, midday and midnight end a range**, as 12:00pm and 12:00am do:
  - "noon to 1pm" and "12 noon-1pm" span 60 minutes;
  - "9:00 - noon" spans 180;
  - "10pm to midnight" spans 120.

  This applies to the user's words and to a reply's lines. "After noon" spans nothing. A bare hour that starts such a range is a time, as one that starts "9-11am" is: "from 9 until noon" starts at 09:00, "9 to midnight" at 21:00.
- **Hours in words or with "o'clock"** source the hour:
  - An hour word sources its hour when am or pm follows it: "nine am" is 09:00, "twelve p.m." is 12:00.
  - With "o'clock", a word or a digit sources the hour in the half of the day the words after it name: "in the morning", "in the afternoon", "in the evening", "at night" or "tonight". With none named, it sources both halves, since the hour is the user's and the half is the agent's reading.
  - A digit or word hour followed by its half of the day sources it in that half: "9 in the morning", "three in the afternoon". "Twelve at night" is either half, since the words say less plainly which.
  - "Half past nine" and "a quarter past 9" source 9:30 and 9:15, and "quarter to ten" sources 9:45, in the half that am, pm or the words after them name, or in either half.
  - An hour word with its minutes in words, such as "nine thirty", "ten oh five" or "seven forty-five", sources the time only when am, pm or a half of the day follows. Without one, "nine thirty" may be a count.
  - An hour word alone is a count: "nine people", "at nine" and "I am three days out" source no time.
- **"9h00" and "17h30"**, and four digits with "hours", "hrs" or "h" ("1700 hours", "0900h"), source that 24-hour time. A bare "0900" still sources nothing.
- **The day of the month in words** sources the date: "September eighteenth", "September the eighteenth", "Sept. eighteenth", "the twenty-first of June", "June twenty first".
  - The month must be its name or its abbreviation with a period. "May" counts only with its capital, so "you may first want to check" and "this could mar the first draft" name no date.
- **Spreadsheet and European dates**:
  - "18-Sep" and "18-Sep-2027" source the date. "Sep-18" does not, since a spreadsheet writes September 2018 that way.
  - "2027-9-18", "2027.09.18" and "2027.9.18" source it.
  - "18.09.2027" and "18.09.27" source it, as "18/09/2027" already did. As around a slash, the two numbers count in either order. "18.9" with no year is a decimal and sources nothing, and so does a version string such as "v18.09.20".
- **Money scales**:
  - "MM", "mn" and "mil" are millions, as a bare "M" already was after a currency sign.
  - A currency word after the scale letter counts as the sign: "$2.5MM", "€2.5mn", "$2.5 mil" and "2.5m dollars" are 2,500,000.
  - "5m of cable", "5 mil plastic" and "2.5M users" stay numbers.
- **Cents**: "50 cents" with no currency sign also sources $0.50, as well as 50. "$.50" sources 0.5. With a minus before it ("-$.50") or a scale after it ("$.5M"), it sources nothing.
- **A reply line names the same values** when the gate decides whether a reply has stated a problem. "Did you mean doors at nine am?" names 09:00, and "Is the deadline September eighteenth?" names 09-18. So the turn ends once the reply asks the user, even when the reply writes the value in words.

Each change only lets a value count as the user's, or lets a line count as stating it. None adds a problem the gate did not report before. The risk is the other way: a word read as the wrong value could hide a value the agent made up. The negative cases above keep the common words that name nothing from sourcing anything.

## Also: hooks skip argparse

Each hook call imported argparse and built the parser for all eight commands, which took about 5 ms. `record.py` now reads the exact command line the hook scripts pass (`show`, `pre-write` or `stop-gate`, then `--record PATH`) itself, into the same arguments. Any other command line, including one argparse would refuse, goes through argparse as before. `rumbo/tests/test_hook_startup.py` checks that both readings give the same arguments for each hook command. It also checks that any other form falls back to argparse, and that a hook call never imports argparse. A prompt in a project with no record went from about 30 ms to about 26 ms.

## Evidence

- **`rumbo/tests/test_spoken_times.py`** has 26 tests, positive and negative, for each reading above, including the reply side. 20 of them fail on 0.3.47; the others are the negative cases, which pass on both versions. One of the 20 checks that the reply-side reader returns False for a value that is not a clock time or date, such as "²:00". 0.3.47 raised on that value whenever the line lacked its minutes. Validation rejects such a record before the gate reads replies, so this is only a guard.
- **The phrasing probe** is now `rumbo/tests/test_phrasings.py`. It misses 9 of the 152 phrasings, down from 23, and on 0.3.47 it fails the 14 phrasings that 0.3.48 reads. The ones left are "at 9", "0900", "doors 9-5", "1:30 long", "1 5 0", "$1 200", "hour-long panel", "half a dollar" and "two and a half million dollars". The first six are ambiguous, and the check should not guess at them.
- **A differential harness**, kept outside the repository, ran 0.3.47's and 0.3.48's `record.py` side by side. On the final code, two sets of inputs gave identical exit codes, output and errors under both versions: 1,350 hook and command runs through `main()` on randomized records built from eval case 14, and 155,435 cases from the hook-fuzz generators over 40 minutes. A further 2,250 runs comparing 0.3.46 with this code, covering both releases, found no difference either. Records that do not use these phrasings behave exactly as before.
- Hook times on records of 30 KB to 400 KB are within 5% of 0.3.47's.
- The whole adapter suite (639 tests) and the repository suite (557 tests) pass.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to 0.3.47. Records and session markers are unchanged, so no data migration is needed. A value that 0.3.48 reads as sourced is reported as `UNSOURCED` again under 0.3.47.
