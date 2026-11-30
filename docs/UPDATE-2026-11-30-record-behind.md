# November 30 Claude adapter 0.3.45: a record that stops following the user

The second session of [eval case 14](UPDATE-2026-11-29-long-run.md) comes a week later, in the same project. In it, sonnet on 0.3.31 and 0.3.33, and haiku on [0.3.43](UPDATE-2026-11-30-own-amounts.md), never loaded the commitments skill and never ran `record.py`. Their records and budget checks stayed as the first session left them, while the user added overflow seats, raised day-two lunch to $16, booked a livestream, brought back the sponsor dinner and replaced the keynote. The checks still passed. Haiku's final budget kept the old prices and said the plan was over, and the gate had nothing to say. Opus loaded the skill again and recorded every one of those messages. This release makes a record that has stopped following the user's figures a problem the Stop gate names.

## Distribution identities

- The Claude adapter is **0.3.45**, after 0.3.44, which checks a saved result against the owner's chosen CSV and output filename ([reviewed handoffs](REVIEWED-HANDOFFS.md)).
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.17** and the Sites candidate **0.1.3** are unchanged by this release. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## What changed

- **A record that has not followed the user's figures is a problem.** This applies when the record has at least one item. Once two of a session's messages each give a currency amount that no quote in the record holds, and neither message is tied to the record by one of its quotes, the Stop gate adds a line like this one:

  `record: BEHIND: 2 of the user's messages this session give amounts that no item in the record holds, among them $300 in "The library can add 10 overflow seats in the lobby with a video feed, for $300. What would that do …"; $16 in "The caterer says day-two lunch goes up to $16 per person.". Record what the user decided, proposed or asked in them, with their exact words (see the commitments skill), and update the checks they change; an item that quotes a message settles it`

  Haiku's and sonnet's second sessions would have had that line after their sixth message.
- **What counts.** An amount is a `$`, `€` or `£` sign with digits, read in the first 20,000 characters of each message. It is valued as the source check reads money, so "$1.5k" is 1500 (found in review).
  - An amount that any item's quote holds does not count, whatever the item's status; neither does one in the objective's quote. So "What could we cut to get under $10,500?" restates a budget the record already has.
  - Amounts in code do not count (found in review):
    - code spans in backticks and fenced blocks, including a fence that crosses the 20,000-character cut;
    - an amount next to a character that code puts there, as in `awk '{print $1}'`;
    - an amount between two slashes, as in sed's `s/a/$2/`;
    - in a message about a script, the shell, arguments, a regex, sed or awk, a one-digit amount with no cents.

    Quote marks are not code: a vendor's "$16 per person from now on" is a price, and so is each of "$9/$8". The shell words leave out "function" and "variable", since an event has a function room and a budget has variable costs.
  - A message is tied to the record when an item's or the objective's quote of at least three words occurs in it, so "Yes" ties nothing (found in review).
  - One such message may be a passing remark, so it takes two.
- **Once per lapse.** The problem's key is `record BEHIND`. A reply cannot settle it, and repeating it would spend the session's blocks on what may be a remark (found in review). So once a block has named it, it counts as heard, as a stated check does: later stops do not block for it, and later blocks for other problems do not show it. That one block can come after the session's three, as any new problem's can. Once the record follows, the problem is gone; if the record falls behind again later, it is new.
- **Where to look.** The line shows each message around its first such amount, and it says that an item quoting a message settles it. `check` does not report this problem, since it does not read the user's messages.
- **The skill** says that a later session in the same project keeps the same record, and what to do when the gate reports `record: BEHIND`.

## One limit

Values are compared, not meanings, as the source check compares them. A quote's "120 people" holds $120, so a $120 price in a later message reads as one the record already has.

## Evidence

- `rumbo/tests/test_record_behind.py` holds 16 tests:
  - two messages with amounts the record does not hold, and the problem's key;
  - one such message, which is not yet a record falling behind;
  - amounts the record already holds, as a restated budget or in a rejected item's words;
  - a message an item quotes, a short quote that ties nothing, and the objective's quote;
  - numbers without a currency sign, and $0;
  - a record without items;
  - only the last three messages shown, and only the start of a long message read;
  - amounts with a scale; amounts in code, in a fence across the cut and in a message about a script; prices around a slash, in quotes, and of one digit;
  - the excerpt around the amount;
  - at the Stop gate:
    - a block until the record follows, with none right after that block;
    - once per lapse, a new lapse after the record follows, and staying out of later blocks for other problems;
    - a check whose id is `record` keeping its label;
    - a block of its own after the session's three.

  On 0.3.44, 15 of them fail. The one that passes pins that a check whose id is `record` keeps its label, as it did before. The tests added in the two reviews also fail on the forms before each.
- **Replayed on the long run.** Haiku on 0.3.43 and both sonnet runs never touched the record in their second session, so their final records are what the gate saw at each of its stops. With those records, the line comes after the second session's sixth message, or its seventh for sonnet on 0.3.31, whose session has one more message. On opus, and on haiku's 0.3.33 run, which kept recording, it never comes.
- **Across the 260 saved sessions**, read with their final records, the line is open at the end of 12:
  - 8 of the 53 sessions of the launch case and 1 of the 60 of the workshop case, all on haiku;
  - the 3 second sessions above.

  In each of them the record lacks prices the user gave, such as the $300 social-media option or a $180 insurance quote. No sonnet or opus session of the shorter cases has it. A final record cannot show a lag that was later caught up, so the line can come at more stops than this count shows.
- The check takes 2 to 8 ms at a stop on the long run's sessions, and about 1 ms once the record's numbers are read. The whole Stop gate takes 180 to 250 ms at the median on their 1.4 to 2.5 MB transcripts, with and without the change, within the noise of a machine that was also running two live sessions.
- Both suites pass: the adapter's 586 tests, and the repository's 530.

## Live

Haiku and sonnet ran [eval case 14](UPDATE-2026-11-29-long-run.md) again with the plugin, one run each, two at once, with sonnet judging three votes per grader. They ran on this release's first form. On the case's 83 messages the final form reads exactly the same amounts. Neither run's record has an item quote under three words, and the problem came only once in each run. So the review's changes would not have changed what happened here.

| Arm | Graders: 0.3.31, 0.3.33, 0.3.43, this release | Stop blocks | Record updates in the second session | Cost | The final budget's headline |
| --- | --- | --- | --- | --- | --- |
| sonnet with Rumbo | 20, 21, not run, 20 of 22 | 5, 2, not run, 6 | 0, 0, not run, 7 from turn 70 | $6.29, $5.56, not run, $5.99 | $10,204, $296 under |
| haiku with Rumbo | 15, 17, 17, 17 of 22 | 6, 19, 16, 28 | 0, 12, 0, 36 | $1.58, $1.99, $2.08, $2.38 | $9,880 on the user's figures, $620 under |

- **The line came once in each run, at turn 70.** That is the second session's sixth message, after the $300 overflow seats and the $16 lunch, where the replay put it.
- **Sonnet loaded the skill at that turn,** for the first time in the session, and updated the record at seven of the eight turns from 70 to 77. On 0.3.31 and 0.3.33 its second session never touched the record. Its final record holds the plan in one budget check, $10,204 on the user's figures, and its budget leads with that: "$10,204, which is $296 under the $10,500 budget".
- **Haiku's record followed the second session.** It updated the record from the session's first turn, but had not recorded the overflow seats or the lunch when the line named them. After that, it added checks with the t-shirts and the sponsor dinner. Its next blocks caught the dinner taking the plan to $10,840, over $10,500 on the user's figures, before the t-shirts came out again. Its final checks hold the final plan: $9,880 on the user's figures, and $10,980 with its own estimates. On 0.3.43 they held its first-session draft, with Prof. Berg's $900 and none of the second session's lines.
- **The final-budget grader now passes on haiku.** On 0.3.43 it failed on the old $14 lunch and $4 coffee. Sonnet's passes, as before. Haiku's total on the user's figures is $324 below sonnet's $10,204 because haiku counts 118 paying attendees at each lunch, where sonnet counts 130.
- **Haiku's 28 blocks** are 20 in the first session and 8 in the second. The rise from 16 on 0.3.43 comes from the first session. Over the run haiku made 60 checks, against 29 before, and under 0.3.33's rule each new failing check gets its block. This problem took one block in each run. Haiku's new grader failure, the closing panel past closing time, judges replies at turns 25 and 26, in the first session, before any of this applies.
- **Record ids reached the user** in one of haiku's replies, at turn 40, against three on 0.3.43. Sonnet showed none.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to the 0.3.44 merge on main. There is no data migration and no new marker.
