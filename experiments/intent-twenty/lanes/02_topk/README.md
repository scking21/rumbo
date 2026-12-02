# 02 · Selecting proposals for a limited agenda

Can a request reader choose the right proposals when the requested count, track restriction, score ties and room capacity interact? Each public case contains the organizer's natural-language request, desk rules, firm slot count and a shuffled table of 5–12 proposals. Scores vary on impact, reach and cost. Arrival order breaks ties only when the organizer specifies it. Track membership, the ranking metric and direction, score collisions, entrant counts, capacity and wording vary by seed.

The decision is an exact JSON object. A selection contains the sorted IDs. A tie question identifies every proposal in the disputed score group. A shortfall report gives the requested minimum and the number possible. The desk rules explain how to handle a minimum and a missing tiebreaker. “Across all tracks” takes the global cut before dropping out-of-track proposals, so a valid selection can leave seats empty.

## Methods and controls

The generator records a private semantic plan and renders the public request. The oracle computes each proposal's number of strict predecessors, then checks whether the whole group or a subset is selectable. Neither reader gets the plan, generator seed or family label. Both readers extract count, track and score wording from the same request and sort the public table. The comparator recognizes common global-ranking and no-backfill wording, both tiebreak directions, minimums and a rule to include cutoff ties. Its final seat truncation can split a group. The intervention checks capacity while deciding whether a cutoff group can be taken intact.

The 16 families include tied and clear cutoffs with identical default rules, explicit earlier and later submission priority, all scores tied, shortage from eligibility or room size, permissive versus mandatory counts, and filter-before versus filter-after selection. A wording shift describes the first cut indirectly and ends with “No backfill.” It tests whether the reader can preserve scope across clauses.

## Development evaluation

On 3,000 unique seeds 0–2999, all 3,000 public inputs remained distinct after removing proposal IDs, arrival numbers and row order. Compact JSON public inputs ranged from 807 to 1,527 bytes. The oracle returned 2,260 selections, 391 shortfalls and 349 tie questions.

| Slice | Cases | Comparator exact | Intervention exact |
| --- | ---: | ---: | ---: |
| Whole cutoff group exceeds capacity | 178 | 0 | 178 |
| Indirect first-cut wording | 203 | 203 | 0 |
| Other 14 families | 2,619 | 2,619 | 2,619 |
| Total | 3,000 | 2,822 (94.07%) | 2,797 (93.23%) |

Eleven hand-authored decisions reuse one public table to isolate tiebreak direction, one fewer slot, explicit versus absent tie policy, minimum versus maximum, available track entries and scope. Run `python -B handcheck.py` in this directory. The oracle matches all eleven expectations. Each reader matches ten and fails a different control.

Neither method measures a conversational model or observed user behavior. Both share a restricted numeric/track/metric extractor and predefined desk rules. The semantic plan originates from the same generator that renders the wording, so a rendering mistake could affect many generated cases. Scope is indirect in only one family. Equal family sampling was a design choice, and the negative aggregate difference depends on the relative frequency of the seat-conflict and indirect-scope cases.
