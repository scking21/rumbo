# Explain a plan

Use `explain` before relying on a schedule or budget. It reads a decision record and returns JSON. It leaves the record, session markers and ledger untouched.

## Try a budget

Run these commands from the source checkout. In the local Codex package use `scripts/commitments.py` in place of `rumbo/scripts/record.py`.

```sh
example="$(mktemp -d)"
cat > "$example/plan.json" <<'JSON'
{
  "version": 1,
  "objective": {
    "text": "Plan the workshop",
    "quote": "Budget $100. Room costs $40. Tickets cost $12 each for 4 guests. Each line can be at most $55."
  },
  "items": [],
  "checks": [
    {
      "id": "workshop",
      "kind": "within_budget",
      "amounts": [40, {"unit": 12, "quantity": 4}],
      "total_cap": 100,
      "item_cap": 55
    }
  ]
}
JSON
python3 rumbo/scripts/record.py explain --record "$example/plan.json" --review-roles
```

The room costs $40 and the tickets cost $48, leaving $12 of the $100 budget. A fifth ticket would fit the total exactly, but the ticket line would cost $60. The $55 item limit allows **four tickets**. The report gives `total_margin` of `"12"`, ticket `item_margin` of `"7"`, and `maximum_whole_quantity` of `"4"` limited by `item_cap`.

## Read the result

- Read `status` first. `FAIL` means the arithmetic fails. `UNSOURCED` means the arithmetic passed but a value lacks support. Inspect `unsourced` even on a failure. Replaced or dropped checks appear as history with no current calculation.
- Money, quantities and margins are decimal strings to preserve the digits in the record. Negative margins show the amount over the limit. A quoted 50 cents supports 0.50 in a budget expressed in dollars. Use one currency throughout.
- Each unit line holds every other line fixed. Divide the smaller of the remaining total and the optional item cap by the unit price and round down to a whole quantity. This is a replacement quantity. Adding the maxima of several lines can overspend the same remaining money.
- `infeasible` means other lines already violate a limit, even at zero quantity on this line. `no_price_limit` means a zero unit price imposes no budget limit once other lines fit. Supply and availability are outside this calculation.
- `fits_window` reports finish, deadline and signed minutes left. Set `end_next_day` for overnight windows. `before` allows equality and reports the second date minus the first in days. Month-day dates assume the same year. Specify both years for a crossing into January.

## Keep a range as a range

“Catering is $45 to $60 a head for 40 to 50 guests” is not $52.50 for 45. Write both ends in place of the number: `{"unit": [45, 60], "quantity": [40, 50]}`, or `[30, 45]` in `segments_min`. The check passes only when the highest case fits, and its line gives both ends. When it does not fit, the line says how far the ranges have to stay down for the plan to hold. `explain` adds `lowest_total`, or `shortest_min` and `earliest_finish`. The ranges count as independent, so the highest total assumes every one of them comes out high; it is the total you cannot exceed, not the likely one.

## Check a questionable assignment

Suppose a quote says “The venue costs $900. Our total budget is $100.” A record that puts 100 in `amounts` and 900 in `total_cap` fits mathematically. The ordinary check flags the reversal when the recorded price appears only as a limit and the recorded limit appears only as a price. A line allowance within a larger unlabeled total can still pass. A handoff requiring that check cannot count the outcome as verified.

When the words just list numbers, the original value check can still pass. Inspect `price_or_total_roles_unconfirmed` for prices and total limits lacking a recognized label. For each uncertain pair of quoted values, the helper exchanges one price with the total cap, keeps the quantity and other lines fixed, and reports the alternative only if the arithmetic outcome changes. `role_sensitive_fields` lists those prices. With `--review-roles`, an otherwise passing sensitive check returns `REVIEW`. Compare the actual quote with the proposed plan before proceeding. This option can flag valid plans too.

A line such as “We allocated $35 to printing” under a separate “Total budget $150” can carry `"basis": "allocation"` in the output. A fixed allowance can cover the printing line. It does not establish a $35 price per copy. Two unspecified caps, a bare number and a budget with several competing interpretations can still require review.

To use the same sensitivity check when handing off verified work, bind the budget ID to an outcome with `required_checks` and run [handoff with role review](REVIEWED-HANDOFFS.md#review-uncertain-budget-assignments).

This review recognizes a limited set of English labels near a value. It cannot establish a complete interpretation, associate every quantity with its item, or verify the source transcript. The alternative calculation never edits a decision. The ordinary check and handoff retain their default behavior when the option is absent.

Exit 0 means no active problem was reported. Exit 1 covers an invalid record, a failed or unsourced check, and an opt-in review. Exit 2 indicates a tool or file error. See the [record specification](../rumbo/SPEC.md) for the input rules.

## Keep years with their dates

“Review on 2027-03-20. Deadline 2026-03-21.” misses the deadline by 364 days. If someone exchanges just the years in a `before` check, the recorded arithmetic shows 366 days to spare. The source check now marks the swapped years `UNSOURCED` and names the two unsupported dates. A year stated once for otherwise undated month and day pairs still counts. A yearless check still compares dates within a single reference year.

The reader recognizes explicit numeric dates and common month names with a four-digit year. Two different dates can still be assigned to the wrong events, and a slash date such as 3/4 can be ambiguous. Check the original wording. In a `fits_window` check, a direct range such as 23:35:00 to 00:15:00 supplies 40 minutes. The end still requires `end_next_day: true`. An explicit clock label can touch the time, as in `Start:23:35:00 to End:00:15:00`. Supported labels are start, end, finish, window, time, from and until. The reader does not round nonzero or fractional seconds.

## Check which quantity goes with each price

A quote for two tickets at $20 and ten passes at $90 totals **$940**. Exchanging the group sizes gives **$380** and looks affordable under a $500 limit. Every number still appears in the quote. Run this example from the source checkout to see both assignments.

```sh
example="$(mktemp -d)"
cat > "$example/group.json" <<'JSON'
{
  "version": 1,
  "objective": {
    "text": "Price the visit",
    "quote": "Tickets cost $20 each for 2 people. Passes cost $90 each for 10 people. Total budget $500."
  },
  "items": [],
  "checks": [{
    "id": "visit",
    "kind": "within_budget",
    "amounts": [{"unit": 20, "quantity": 10}, {"unit": 90, "quantity": 2}],
    "total_cap": 500
  }]
}
JSON
python3 rumbo/scripts/record.py explain --record "$example/group.json" --review-pairings
```

The command reports `REVIEW` and exits 1. In `quantity_pairings`, each entry in `quantity_from` identifies the original line supplying the quantity for the corresponding entry in `rate_lines`. Indices start at zero. A fixed amount stays on its own line.

| Assignment | Quantity source lines | Total | Largest line | Within limits |
| --- | --- | ---: | ---: | --- |
| Minimum | `[0, 1]` | $380 | $200 | Yes |
| Maximum | `[1, 0]` | $940 | $900 | No |

The two extremes cover both the total cap and a common per-line cap. Pairing higher rates with lower counts minimizes both. For rates a ≤ b and counts x ≤ y, changing ax + by to ay + bx reduces the sum by (b − a)(y − x), and neither new product exceeds by. Repeating this exchange sorts the assignments. Pairing high rates with high counts maximizes both. Sorting the rates and quantities takes O(n log n) comparisons for n unit lines.

Only passing budgets with two or more unit prices can change to `REVIEW` under this option. A failed or unsourced check keeps its original result. `sensitive` means some assignments pass and others fail. When counts refer to incompatible units, an alternative may be physically meaningless. Verify against the original wording even when the assignment would fit either way. No number is corrected automatically.

Add the option to a [reviewed handoff](REVIEWED-HANDOFFS.md#review-uncertain-budget-assignments) to check budgets attached to requested outcomes. Use it alongside `--review-roles` to check uncertain price and limit assignments as well.
