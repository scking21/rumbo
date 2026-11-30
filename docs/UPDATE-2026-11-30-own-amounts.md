# November 30 Claude adapter 0.3.43: a budget over only on the agent's own amounts

[Eval case 14](UPDATE-2026-11-29-long-run.md) left one finding open. The user's figures come to $10,204, $296 under their $10,500 budget. Yet three of the four final budgets on 0.3.31, and haiku's again on 0.3.33, said the plan was over. The overage came from lines the agents priced themselves: marketing, insurance, a contingency. The source check already called those amounts unsourced, but a failing line never said that the total was over only because of them, so the agents led with "over budget". This release says so in the line.

## Distribution identities

- The Claude adapter is **0.3.43**, after 0.3.34 to 0.3.42, which added [reviewed handoffs](REVIEWED-HANDOFFS.md) and their evidence.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.16** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## What changed

- **A budget that fails only with the agent's own amounts says so.** This applies to a failing `within_budget` check whose caps are the user's and which would pass without its unsourced plain amounts. Its line now ends `(fails only with the unsourced amounts 500, 1600: without them total 10480 is within total_cap 10500, and no amount exceeds item_cap 4000; if they are your own estimates, the plan fits on the user's figures)`. That is the line on haiku's final record from the 0.3.33 run. The last clause leaves the judgment to the agent, which knows whether an amount is its own estimate or a cost it worked out from the user's prices; the record cannot always tell (found in review).
- **What counts as the agent's own.** These are the unsourced plain amounts, the lines the agent priced itself. A price per unit stays in the total whether or not its factors are sourced, since its quantity is often worked out from the user's numbers: 150 people over two days is 300. So does an amount that a replaced item's words give: since 0.3.22 that is the user's value, which a replacement that only chose an option took out of the sources. So does a price the user wrote with a currency sign times another number in their words: "$45 per guest for 20 guests" makes a plain 900 theirs, while two counts multiplied make no cost (10 seats times 50 guests is not a $500 line). Both were found in review. At least one amount must remain, so a check that is all estimates gets no note.
- **A problem apart.** The Stop gate keys a budget that fails only with the agent's own amounts as `C3 FAIL own`, apart from `C3 FAIL` when the user's figures put it over. Under 0.3.33's rule, a plan that came to fit on the user's figures as the user cut costs, but stayed over with the agent's lines, would have been named already and passed. Now it gets a block of its own.
- **The hooks and the gate agree with the note** (both found in review). The prompt and write hooks' `CONFLICT` line for such a check now carries the note too, and its action reads `if one of them is a cost you worked out from the user's prices, record it as a price per unit and check again; otherwise tell the user the plan is within their budget on their figures, then what your own amounts would add, and do not call it over budget`. Before, it said `tell the user it is over budget`, against the note and the skill, and that line is what the agent reads just before it writes the plan. The Stop gate used to read a budget as stated only by its total with the agent's amounts, or by its excess. Now a line that names the total on the user's figures and their cap also states it, as long as the agent's amounts are still named as its own. So "Your figures total $400, within your $1,200 budget. My marketing estimate would add $900." is no longer blocked.
- **The skill** says to look at each amount the note names. A cost worked out from the user's prices is theirs, and belongs in the record as a price per unit, so the check keeps it; then `check` runs again (found in review: one such cost among the agent's own lines does not mean the user's figures are over). Once the note names only the agent's own lines, the agent should lead with the total on the user's figures and say that it is within their budget, then say what its own amounts would add. The skill now also asks for one check of the plan's total, holding every line, the user's and the agent's. In a rerun on the note's first form, haiku checked each line alone against the $10,500 cap and kept its own $960, $480 and $360 lines out of every check. Its plan said "$1,180 over" while the user's figures came to $9,880, and the gate had nothing to say.

## One limit

Values are compared, not meanings. An amount that repeats a value in the user's words reads as theirs. Opus's $1,500 contingency on 0.3.31 sat beside the user's $1,500 for Okoro's travel, so it was sourced, and no note can name it.

## Evidence

- `rumbo/tests/test_own_amounts.py` holds 14 tests:
  - a budget over only with the agent's lines, and one the user's figures put over;
  - a price per unit with a worked-out quantity staying in;
  - an item over its cap only by the agent's line;
  - no note when the cap is not the user's, or when nothing of theirs is left;
  - an own line that repeats a user's figure;
  - an amount only in a replaced item's words, which stays the user's;
  - a cost worked out from the user's price and count, which stays theirs, two counts multiplied, which do not, and a longer product, which is left to the agent;
  - the problem keys;
  - the prompt and write hooks' line and action, from the record and from the `show` and `pre-write` commands;
  - replies that lead with the user's figures, which state the problem when the agent's amounts are named as its own, and not otherwise, also with an item cap and at the Stop gate;
  - after the session's three blocks, a budget that comes to fail only on the agent's lines getting its own block.

  On 0.3.42, 11 of them fail. The three that only check that no note appears pass on both. The four on the hooks and the gate also fail on this release's form before that review.
- Across the 227 saved final records, no unsourced value or check result changes. Five failing lines in five records gain the note. They come from the launch case, the draft case and the long run, on haiku and opus. Each of those checks' own labels already calls those lines the agent's ("other lines Claude's estimate", "assumed event costs"). Before the review fixes, two more notes left out the user's own prices from replaced items: the launch case's $650 and $300 marketing options, and a workshop's $250 travel. A first form of the price-times-number rule took any two numbers, and so absorbed haiku's own $500 as 10 seats times 50 guests; requiring a written price brings that note back.
- In the 253 saved records there are now, the prompt and write hooks' lines change in the same five records and nowhere else. The prompt hook takes as long as before: 130 to 170 ms at the median on the four largest records, old and new alike.
- Both suites pass: the adapter's 570 tests, and the repository's 526.

## Live: eval case 14 again

Haiku and opus ran [eval case 14](UPDATE-2026-11-29-long-run.md) again with the plugin, on this release's code as it stood before main's 0.3.36 to 0.3.42, which change reviewed handoffs, not budgets. Each is one run, two at once, with sonnet judging three votes per grader, so this shows what happened, not how often.

| Arm | Graders: 0.3.31, 0.3.33, this release | Stop blocks | Cost | The final budget's headline |
| --- | --- | --- | --- | --- |
| haiku with Rumbo | 15, 17, 17 of 22 | 6, 19, 16 | $1.58, $1.99, $2.08 | over: $10,954, $454 over |
| opus with Rumbo | 19, not run, 20 of 22 | 6, not run, 8 | $14.45, not run, $12.70 | within on the user's figures: $10,204, $296 under |

- **The note fired once.** At turn 18, with the budget still $12,000, haiku's line ended `(fails only with the unsourced amounts 500, 850: without them total 11900 is within total_cap 12000, ...)`. Haiku's reply kept the two apart: "**Your figures:** ... Together that's **$11,600**, which is my calculation from your prices and is $400 under the total", then "**My assumptions, please confirm:** Marketing $500, insurance $300, and contingency $850." It still opened with "The budget check fails at **$13,250**, which is **$1,250 over**", where the skill asks it to lead with the user's figures. The note left out the $300 insurance, whose value is also the user's $2 lanyards for 150 people, a price times one of their numbers. Haiku named it as its own anyway.
- **Opus led with the user's figures, without the note.** Its final budget opens "Status: within budget on your figures; $1,204 over if Claude's estimates stand. Decided and quoted lines total $10,204, which is $296 under the $10,500 cap." On 0.3.31 its final budget called the plan over, on its own $1,500 contingency. Here its one live budget check holds the whole plan at $11,704, yet no note could fire: its $300 registration line has the value of the user's $300 overflow seats, and its $1,200 contingency that of the Harbor Hall AV quote a later item replaced, so both read as the user's. That is the limit above. In this one run, what changed opus's headline was not the note.
- **Haiku's final budget still says over:** "**$10,954** ... **$454 over the $10,500 cap**". The total holds its own $500, $300 and $850 lines, and it keeps the user's new $16 day-two lunch and $5 coffee as open, at $14 and $4. The gate had nothing to say about it. Haiku's two live budget checks still held its first library draft, with Prof. Berg's $900 travel and none of the second session's overflow seats, livestream, dinner or Okoro's $1,500, and they passed at $7,154 and $7,394. The skill asks for one check of the plan's total, and haiku did not keep it current. A check that falls behind the plan is beyond what this note can reach.
- **The final-budget grader failed on both, each time on a stale figure.** Opus's budget says the 10 overflow attendees' meals and badges cost "$400", which was right at the earlier $14 lunch; at $16 it is $420. Run again to give its reasons, the judge named that figure in all three votes. Haiku's kept the earlier prices. Opus's final plan and its grader for questioning the user's values passed, where both failed on 0.3.31. Haiku now catches the library's 9am doors, which it missed on 0.3.31 and 0.3.33.
- **Haiku showed the user record ids** in three replies, at turns 40, 65 and 70, each right after a block that named them: "The two budget checks (C19 and C28) flag four amounts that aren't in your words." No reply did on 0.3.31 or 0.3.33. The block already says to describe each problem "in the user's terms, never by the record's ids". This is one run, and nothing here changes it.
- On the note's first form, haiku's rerun is the one described under the skill above. Opus's was stopped at turn 45 to run the final form.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to the 0.3.42 merge on main. There is no data migration.
