# December 17: split an overrun fairly among the lines that cause it (Claude adapter 0.3.68)

When a budget or a schedule fails, `check` says by how much: `total 670 exceeds total_cap 600 by 70`. It does not say where the 70 comes from. With three lines that each push the plan over, "which one is the problem" has no obvious answer, and an agent that guesses tends to cut the largest line or the last one added.

0.3.68 answers it with cooperative game theory. `explain` adds an `overrun_split` to every failing `within_budget` total and `fits_window`:

```json
"overrun_split": {
  "rule": "shapley",
  "over_by": "150",
  "lines_that_clear_it_alone": [0, 1],
  "shares": ["58.34", "58.33", "33.33"],
  "rounded": true
}
```

That is a $450 budget against lines of $300, $200 and $100.

## How it splits

Each line is a player in the game v(S) = max(0, sum(S) - limit): how far that set of lines alone would go past the limit. A line's share is its Shapley value, the overrun it adds averaged over every order in which the lines could be added. It is the only split that

- adds up to the whole overrun,
- gives equal lines equal shares,
- gives a line of 0 nothing, and
- adds across games.

In the example the $300 and $200 lines carry equal shares even though one is larger, because each turns the other into an overrun in exactly the same orders. The $100 line matters only once both are in.

`lines_that_clear_it_alone` lists the lines whose removal alone brings the rest within the limit (the swing lines of the Banzhaf index). Here dropping the $300 or the $200 line fits the budget; dropping the $100 line does not.

## What the agent does with it

The commitments skill asks the agent, when a budget or schedule fails, to name the lines carrying most of the overrun and the ones that clear it alone, with their numbers, so the user can choose what to change. It is arithmetic, not a recommendation: the agent still cuts nothing without the user.

## Limits

- The shares are exact fractions, shown to two more decimal places than the inputs and rounded by largest remainder so the shown shares add up to `over_by`; `rounded` says when a share was rounded. Equal lines can differ by one unit of the last place after rounding.
- Up to 16 lines are split exactly, counting subsets by size and sum rather than every ordering (16 lines take about 0.02 seconds). With more lines, a limit below zero or more than 40 decimal places, `shares` is null and `not_computed` says why; `lines_that_clear_it_alone` is still given.
- `item_cap` excesses are per line already and are not split.
- Only `explain` changes. `check`, the hooks and the Stop gate's wording are the same as in 0.3.67.

## Why game theory

The research behind this release surveyed how AI labs use game theory: debate and prover verifier games for honesty, mechanism design and social choice for aggregating preferences, and the Shapley value for fair attribution (SHAP). Rumbo already uses the first idea, since its Stop gate trusts only quotes it can find in the user's own words, as Anthropic's debate experiments trust only verified quotes. This release adds the third.
