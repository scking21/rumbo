# November 30 Claude adapter 0.3.44: a record that stops following the user

The second session of [eval case 14](UPDATE-2026-11-29-long-run.md) comes a week later, in the same project. In it, sonnet on 0.3.31 and 0.3.33, and haiku on [0.3.43](UPDATE-2026-11-30-own-amounts.md), never loaded the commitments skill and never ran `record.py`. Their records and budget checks stayed as the first session left them, while the user added overflow seats, raised day-two lunch to $16, booked a livestream, brought back the sponsor dinner and replaced the keynote. The checks still passed. Haiku's final budget kept the old prices and said the plan was over, and the gate had nothing to say. Opus loaded the skill again and recorded every one of those messages. This release makes a record that has stopped following the user's figures a problem the Stop gate names.

## Distribution identities

- The Claude adapter is **0.3.44**.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.16** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## What changed

- **A record that has not followed the user's figures is a problem.** This applies when the record has at least one item. Once two of a session's messages each give a currency amount that no quote in the record holds, and no item quotes either message, the Stop gate adds a line like this one:

  `record: BEHIND: 2 of the user's messages this session give amounts that no item in the record holds, among them $300 in "The library can add 10 overflow seats in the lobby with a video feed, for $300. What would that do …"; $16 in "The caterer says day-two lunch goes up to $16 per person.". Record what the user decided, proposed or asked in them, with their exact words (see the commitments skill); then update the checks they change and run check again`

  Haiku's and sonnet's second sessions would have had that line after their sixth message.
- **What counts.** An amount is a `$`, `€` or `£` sign with digits, read in the first 20,000 characters of each message.
  - An amount that any item's quote holds does not count, whatever the item's status; neither does one in the objective's quote. Both are read as the source check reads money. So "What could we cut to get under $10,500?" restates a budget the record already has.
  - A message that any item quotes, even in part, has been followed.
  - One such message may be a passing remark, so it takes two.
- **Named once, new again.** The problem's key is `record BEHIND`. It gets a block like any other problem, including a block of its own after the session's three, and it is not named again while it stays open. Once the record follows, the problem is gone; if the record falls behind again later, it is new. The short repeat calls it "amounts from the user's messages that the record does not hold".
- **The skill** says that a later session in the same project keeps the same record, and what to do when the gate reports `record: BEHIND`.

## Evidence

- `rumbo/tests/test_record_behind.py` holds 10 tests:
  - two messages with amounts the record does not hold, and the problem's key;
  - one such message, which is not yet a record falling behind;
  - amounts the record already holds, as a restated budget or in a rejected item's words;
  - a message an item quotes;
  - numbers without a currency sign, and $0;
  - a record without items;
  - only the last three messages shown, and only the start of a long message read;
  - at the Stop gate: a block until the record follows, with none right after that block; the short repeat naming the problem in words; and a block of its own after the session's three.

  On 0.3.43 all 10 fail.
- **Replayed on the long run.** Haiku on 0.3.43 and both sonnet runs never touched the record in their second session, so their final records are what the gate saw at each of its stops. With those records, the line comes after the second session's sixth message, or its seventh for sonnet on 0.3.31, whose session has one more message. On opus, and on haiku's 0.3.33 run, which kept recording, it never comes.
- **Across the 260 saved sessions**, read with their final records, the line is open at the end of 12:
  - 8 of the 53 sessions of the launch case and 1 of the 60 of the workshop case, all on haiku;
  - the 3 second sessions above.

  In each of them the record lacks prices the user gave, such as the $300 social-media option or a $180 insurance quote. No sonnet or opus session of the shorter cases has it. A final record cannot show a lag that was later caught up, so the line can come at more stops than this count shows.
- The Stop gate takes as long as before on the long run's transcripts: 150 to 220 ms at the median on 1.3 to 2.5 MB, with and without the change.
- Both suites pass: the adapter's 580 tests, and the repository's 526.

## Live

Haiku and sonnet are running the case again on this code. Their results go here before this release merges.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to the 0.3.43 merge on main. There is no data migration and no new marker.
