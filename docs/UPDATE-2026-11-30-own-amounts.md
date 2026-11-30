# November 30 Claude adapter 0.3.42: a budget over only on the agent's own amounts

[Eval case 14](UPDATE-2026-11-29-long-run.md) left one finding open. The user's figures come to $10,204, $296 under their $10,500 budget. Yet three of the four final budgets on 0.3.31, and haiku's again on 0.3.33, said the plan was over. The overage came from lines the agents priced themselves: marketing, insurance, a contingency. The source check already called those amounts unsourced, but a failing line never said that the total was over only because of them, so the agents led with "over budget". This release says so in the line.

## Distribution identities

- The Claude adapter is **0.3.42**, after 0.3.34 to 0.3.41, which added [reviewed handoffs](REVIEWED-HANDOFFS.md) and their evidence.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.15** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## What changed

- **A budget that fails only with the agent's own amounts says so.** This applies to a failing `within_budget` check whose caps are the user's and which would pass without its unsourced plain amounts. Its line now ends `(fails only with the unsourced amounts 500, 1600: without them total 10480 is within total_cap 10500, and no amount exceeds item_cap 4000; if they are your own estimates, the plan fits on the user's figures)`. That is the line on haiku's final record from the 0.3.33 run. The last clause leaves the judgment to the agent, which knows whether an amount is its own estimate or a cost it worked out from the user's prices; the record cannot always tell (found in review).
- **What counts as the agent's own.** These are the unsourced plain amounts, the lines the agent priced itself. A price per unit stays in the total whether or not its factors are sourced, since its quantity is often worked out from the user's numbers: 150 people over two days is 300. So does an amount that a replaced item's words give: since 0.3.22 that is the user's value, which a replacement that only chose an option took out of the sources. So does a price the user wrote with a currency sign times another number in their words: "$45 per guest for 20 guests" makes a plain 900 theirs, while two counts multiplied make no cost (10 seats times 50 guests is not a $500 line). Both were found in review. At least one amount must remain, so a check that is all estimates gets no note.
- **A problem apart.** The Stop gate keys a budget that fails only with the agent's own amounts as `C3 FAIL own`, apart from `C3 FAIL` when the user's figures put it over. Under 0.3.33's rule, a plan that came to fit on the user's figures as the user cut costs, but stayed over with the agent's lines, would have been named already and passed. Now it gets a block of its own.
- **The skill** says to look at each amount the note names. A cost worked out from the user's prices is theirs, and belongs in the record as a price per unit, so the check keeps it; then `check` runs again (found in review: one such cost among the agent's own lines does not mean the user's figures are over). Once the note names only the agent's own lines, the agent should lead with the total on the user's figures and say that it is within their budget, then say what its own amounts would add. The skill now also asks for one check of the plan's total, holding every line, the user's and the agent's. In a rerun on the note's first form, haiku checked each line alone against the $10,500 cap and kept its own $960, $480 and $360 lines out of every check. Its plan said "$1,180 over" while the user's figures came to $9,880, and the gate had nothing to say.

## One limit

Values are compared, not meanings. An amount that repeats a value in the user's words reads as theirs. Opus's $1,500 contingency on 0.3.31 sat beside the user's $1,500 for Okoro's travel, so it was sourced, and no note can name it.

## Evidence

- `rumbo/tests/test_own_amounts.py` holds 10 tests:
  - a budget over only with the agent's lines, and one the user's figures put over;
  - a price per unit with a worked-out quantity staying in;
  - an item over its cap only by the agent's line;
  - no note when the cap is not the user's, or when nothing of theirs is left;
  - an own line that repeats a user's figure;
  - an amount only in a replaced item's words, which stays the user's;
  - a cost worked out from the user's price and count, which stays theirs, two counts multiplied, which do not, and a longer product, which is left to the agent;
  - the problem keys;
  - after the session's three blocks, a budget that comes to fail only on the agent's lines getting its own block.

  On 0.3.41 seven of them fail; the three that pin only when no note appears pass on both.
- Across the 227 saved final records, no unsourced value or check result changes. Five failing lines in five records gain the note. They come from the launch case, the draft case and the long run, on haiku and opus. Each of those checks' own labels already calls those lines the agent's ("other lines Claude's estimate", "assumed event costs"). Before the review fixes, two more notes left out the user's own prices from replaced items: the launch case's $650 and $300 marketing options, and a workshop's $250 travel. A first form of the price-times-number rule took any two numbers, and so absorbed haiku's own $500 as 10 seats times 50 guests; requiring a written price brings that note back.
- Both suites pass: the adapter's 566 tests, and the repository's 522.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to the 0.3.41 merge on main. There is no data migration.
