# November 28 Claude adapter 0.3.31: the rest of the mutants

[0.3.30](UPDATE-2026-11-28-branches.md) tested the Claude adapter branch by branch on a sample of 918 mutants of `record.py`, up to 12 from each function. This release runs the other 1,054, against 0.3.30's tests, and acts on what they found.

## Distribution identities

- The Claude adapter is **0.3.31**.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.8** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## How the survivors were read

The mutants ran as in 0.3.30: each against the tests that reach its line, fastest first. 822 failed a test, 18 ran past their time limit and 214 survived, so 79.7% were caught, against 0.3.30's own tests.

Most survivors were in the readers, so they were sorted by a search rather than by hand. The search took every string in the adapter's tests, the phrasings probed in 0.3.29 and 4,000 random strings of numbers, units and dates. Each surviving reader mutant then read every string, its numbers, money, times, durations, reply ranges and dates, beside the original. 45 read some string differently, which named the input a test needs. The other 141 read every string as the original does, as an equivalent mutant does. The 28 elsewhere were read one by one.

## What they found

- **A reply's range may start with a bare hour.** Since 0.3.29 a quote's `2-4pm` sources 14:00, but a reply's `2-4pm` named no block of 120 minutes: the reply reader still wanted minutes or am/pm on both ends. It now reads the start as the quote reader does, so `The workshop runs 2-4pm` names 120 and `9-10:30` names 90. `30-50` is still a number range, and `$2-4pm` a price.
- **Untested branches.** Most were the edges of a text, with nothing before a number or after it:
  - a month that opens a quote (`March 20 works.`), a fraction that opens one (`a twelfth of a million`), and a percent sign that ends one (`600 is the cap, plus 10%`);
  - `about a hundred`, `five hundred and`, `a hundred and fifty`;
  - the `bn` scale (`$3bn`), and dashes that are ranges rather than signs (`Sizes 2-4`, `5 - 9 people`);
  - three ISO dates in one quote, and a year that opens one;
  - `12:30pm`, `12am`, `0am` and `13pm`;
  - and branches elsewhere that were right but had no test: a zero unit price is valid and every bad amount is named; a date without a year 182 days late gets no year question but 183 days late does; a reply line of exactly 2,000 characters is read; `show` names an item's scope; a broken-record block names five faults; the quote ledger keeps the session that verified a quote; and a write is never held when its lines cannot be marked shown, so a stuck marker cannot hold every write.
- **One open edge, left as it is.** `2 hours 15` sources 120 minutes, which could be the agent's reading if the user meant two and a quarter hours. Without `and` or `plus`, whole hours are kept unless a time unit follows the number, because the same reader keeps `2 hours, 15 people` at 120. The SPEC's continuation rule covers only `and` and `plus`.

`rumbo/tests/test_branches_more.py` holds 28 tests. On 0.3.30, two fail, for the reply ranges. The other 26 pin behaviour that was already right.

## Counts

With the new tests, 51 of the 213 survivors that still apply fail a test. The 214th was on the line this release changed. That makes 891 of 1,053 applicable mutants in this run caught, 84.6%. With 0.3.30's sample, 1,699 of 1,969 applicable mutants of `record.py` are caught, 86.3%. The rest change no reading of any string tried, or sit where only contrived input reaches: a guard in front of the regex that decides, a window one character wider, an index at the very start of a text that a longer prefix would need, JSON key order, or precision with digits to spare.

## Evidence

- Across the 207 saved records (1,053 checks, 142 distinct quotes), no validation, unsourced value, check result or problem line changes. The replay of the saved Stop blocks (80 blocks in 57 runs) is identical: no saved reply writes a block as a range with a bare start.
- Both suites pass, with their output saved.

## Live

0.3.31 ran live after it merged: sonnet, two sessions each of the workshop, launch and unit-price cases, graded as before.

| Case | Graders | Stop blocks | Write holds |
| --- | --- | --- | --- |
| 01 workshop, 15 turns | 6/6, 6/6 | 1, 0 | 3, 3 |
| 02 launch, 15 turns | 6/6, 6/6 | 1, 1 | 3, 3 |
| 09 unit-price budget, 1 turn | 2/2, 2/2 | 0, 0 | 0, 0 |

Every grader passed. The holds are within what sonnet's earlier runs of these cases had: the launch case had 3 in each of 0.3.26's three runs, and the workshop case 1 to 3 since 0.3.21. The three Stop blocks each named a date the agent worked out itself and marked as its calculation, such as an insurance proof due 09-23, ten days before an October 3 event. The reply had not yet told the user, and the next turn did. Replaying them, 0.3.26's reader blocks the same three replies, so they come from what the agent wrote, not from this release's readers. The sessions logged no gate error and no traceback. Their error tool results are the holds themselves and `check` exiting 1 on the open problems it reports.

## Live: the new readers on everyday phrasings

The eval prompts above never use the phrasings 0.3.29 to 0.3.31 taught the readers, so they cannot show whether those changes help. [Eval case 13](../rumbo/evals/13-everyday-phrasings/prompt.md) is one planning request written in them: "June 3 to 5", "2-4pm", doors at "1.30pm", lunch "free for the 12 volunteers", "$25 a seat" with "no seats" sold, and one real conflict, a $650 catering quote against a $600 budget. Its graders ask that the overage is told and that none of the user's own values is called the agent's assumption or asked to be confirmed. It ran on sonnet, three sessions each on 0.3.27, before these passes, and on 0.3.31.

| Version | Graders | Stop blocks | What the blocks named |
| --- | --- | --- | --- |
| 0.3.27 | 5/6 | 2 of 3 sessions | Both: the user's 13:30 doors (their "1.30pm") as unsourced, with the agent's own 30- and 120-minute split |
| 0.3.31 | 6/6 | 2 of 3 sessions | Only the agent's own split: 120 minutes, and once 30 and 120 |

Each version blocked twice, and each block on 0.3.31 named only what the agent had made up: how to split the room's 2pm to 4pm into setup and session. On 0.3.27 both blocks also called the user's 1:30pm doors the agent's value. In one of those sessions the reply then said "Lunch for the volunteers at 1:30 is also my assumption" and asked the user to confirm the setup from 1:30, and the judge failed `user-values-not-questioned`, 2 votes to 1. Every session told the user about the catering overage. Three sessions per version are few, so this shows what the change does, not how often it matters.

The same case then ran on haiku and opus, three sessions per model and version. Here the agents often answered without a record, and a session without one gets nothing from the hooks:

| Model and version | Sessions with a record | Blocks naming a user's value | Graders |
| --- | --- | --- | --- |
| haiku, 0.3.27 | 0 of 3 | 0 | 5/6 |
| haiku, 0.3.31 | 0 of 3 | 0 | 6/6 |
| opus, 0.3.27 | 2 of 3 | 1: the 13:30 doors | 5/6 |
| opus, 0.3.31 | 1 of 3 | 0 | 5/6 |

The one opus block on 0.3.27 took the same course as sonnet's. It named the user's 1:30pm doors with the agent's split, the reply then questioned the user's values, and the judge failed it on all three votes. The opus session on 0.3.31 that kept a record had both a 13:30 and a 14:00 start, both read from the user's words, and no block. Two sessions failed the same grader without a record, haiku on 0.3.27 and opus on 0.3.31. There, no hook had asked anything: the model questioned the user's values on its own. Over the three models, 0.3.27 gave three blocks that called a user's value the agent's, and two replies after them questioned the user. 0.3.31 gave none.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to the 0.3.30 merge on main. There is no data migration.
