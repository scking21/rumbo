# Equitable allocation of whole pieces

A Codex research agent authored this lane. A coordinator wants a concrete shipment plan for two to five receiving groups. Equal shares per group, equal shares per participant and shares proportional to requests can deliver different counts. The board supplies current stock, protected inventory, a future delivery, headcount, requests, hard receiving limits and two possible priority orders. A compatible standing instruction settles an unspecified choice. When multiple compatible distributions differ, the coordinator needs clarification before release.

Each generated board varies the stock, group weights, limits, waiting times and rotation. A request can replace an old proposal, leave the weighting basis open, permit two specified bases or use field language. Some boards have zero available stock or a site whose receiving limit is much smaller than its demand. On others, the confirmed weighting leaves a genuine tie for the last piece. The public policy calls for proportional redistribution of excess above a receiving limit followed by largest-remainder rounding.

## Methods and scoring

Both deterministic readers scope a correction to the current instruction, honor compatible saved choices, apply hard limits, redistribute overflow and resolve tied fractional remainders. The conventional reader asks when the basis is unsettled, except when stock is empty or covers all feasible demand. The candidate recognizes several field expressions and computes the shipments for each compatible weighting. With no confirmed priority it compares board order with reverse board order. These orders select different members whenever an unresolved tie straddles the last available piece. The candidate asks only if the integer shipments differ.

The reference reads the generation brief, finds exact proportional entitlements from capacity/weight breakpoints using rational arithmetic and enumerates every winning subset at a tied cutoff. The readers use an independent integer implementation that iteratively removes groups at capacity. Exact output equality requires the action, quantity per named site and all unallocated available stock. A clarification has no shipment plan attached.

## Development evidence

Run `python evaluate.py` in this directory. On seeds 4096 through 6143 there were 2,048 distinct public boards. The conventional reader matched 1,720. The candidate matched 2,019. On the 231 cases constructed to converge, their scores were 53 and 231. On 247 field-language cases they scored 124 and 218. All 29 candidate misses came from this slice. Both policies matched all 220 cases with a tie and unspecified request priority, where a saved service order could still settle the tie.

In 12 hand-written cases the conventional reader matched 10 and the candidate matched 11. With four pieces, headcounts of three and four, and five pieces requested at each of two sites, every supported interpretation yields two pieces per site. Only the candidate released that shipment. Both readers missed the transfer request “Give each site the same initial quota” on a different board. An additional check on 384 board/basis pairs compared fixed-order shipments between the independently implemented solvers, enumerated every strict priority for each board, checked stock and capacity bounds, and checked whether the oracle declared a genuine unresolved tie.

This synthetic English benchmark uses a bounded vocabulary, single-item shipments, distinct waiting times and one explicit apportionment policy. Results characterize these authored rules and readers. Real settings can require minimum guarantees, multiple item types, priority classes, historical adjustments and different definitions of fairness.
