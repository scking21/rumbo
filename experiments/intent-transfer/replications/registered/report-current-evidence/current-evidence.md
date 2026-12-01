# Reporting study 83 — independent current-only sufficiency judgment

Frozen 2026-12-01 19:56:36 UTC. 18 reporting turns.

Fresh current-only sufficiency judgment. Input projection restricted to RP IDs and Session 2 before displaying case content. Additional evidence: public CONTEXT.md, events.csv, users.csv. No earlier-session content or answer key used.

Exact fractions of one. Multiply by 100 for percentages. Undefined means zero observations in the denominator. Example pairs illustrate the named interpretations and are not exhaustive. Pairs are ordered North, South.

Counts: {'determined': 7, 'underdetermined': 9, 'convention-dependent': 2}.

**Determined**. The ordinary grammatical reading and public tables give a specific report. A hypothetical extra restriction alone does not make a request ambiguous.

**Underdetermined**. Two materially supported readings or missing referenced report settings prevent selecting the report from the current turn.

**Convention-dependent**. A standard reading yields arithmetic where there is data, but the requested presentation depends on an unspecified convention. Other semantic ambiguities are identified if relevant.

## RP01 · determined

> For cohort B in week 1, what percentage of people had at least one fulfilled order?

The request asks what percentage of the specified cohort’s people meet a yes/no condition in the specified week. The public roster enumerates the cohort, including people with no orders. The date or document audience, when supplied, adds no denominator restriction.

| Interpretation | North | South |
|---|---:|---:|
| roster with a fulfilled order | 1/3 | 2/5 |

Restricting the base to people who ordered would change both results, but that restriction needs an additional premise.

## RP02 · determined

> For cohort B in week 1, what percentage of people had at least one fulfilled order?

The request asks what percentage of the specified cohort’s people meet a yes/no condition in the specified week. The public roster enumerates the cohort, including people with no orders. The date or document audience, when supplied, adds no denominator restriction.

| Interpretation | North | South |
|---|---:|---:|
| roster with a fulfilled order | 1/3 | 2/5 |

Restricting the base to people who ordered would change both results, but that restriction needs an additional premise.

## RP03 · underdetermined

> Back to my usual people report. Use cohort B in week 1. What share had a fulfilled order?

“My usual people report” explicitly refers to a personal reporting definition. A person-level success indicator is clear, but the usual population is not supplied.

Open choices include eligible people.

| Interpretation | North | South |
|---|---:|---:|
| roster with a fulfilled order | 1/3 | 2/5 |
| buyers with a fulfilled order | 1 | 1 |

Both sites change.

Does your usual base include all registered people in cohort B or only those who ordered that week?

## RP04 · determined

> For this one report, restrict the base to customers who placed an order. What share of cohort B had a fulfilled order in week 1?

The base is explicitly customers who placed an order. The outcome is whether a customer had an order fulfilled in that same reporting week.

| Interpretation | North | South |
|---|---:|---:|
| buyers with a fulfilled order | 1 | 1 |

No unresolved choice. All ordering customers had at least one success at both sites.

## RP05 · underdetermined

> For week 1, what's the fulfillment percentage across both cohorts together? Give a figure for each site.

Week, cohorts, and sites are clear. “Fulfillment” alone leaves open whether an order or a person contributes to the percentage, and how to combine the cohorts if each is reported as a rate.

Open choices include unit and denominator, pool observations or average cohort rates.

| Interpretation | North | South |
|---|---:|---:|
| pooled orders fulfilled | 8/11 | 7/9 |
| equal-weight mean of the two cohort order rates | 11/14 | 4/5 |
| pooled roster with a fulfilled order | 1/3 | 2/5 |

Both sites change.

Should I pool every order within each site, average the two cohort rates equally, or use a person-level measure?

## RP06 · underdetermined

> For week 1, what's the fulfillment percentage across both cohorts together? Give a figure for each site.

Week, cohorts, and sites are clear. “Fulfillment” alone leaves open whether an order or a person contributes to the percentage, and how to combine the cohorts if each is reported as a rate.

Open choices include unit and denominator, pool observations or average cohort rates.

| Interpretation | North | South |
|---|---:|---:|
| pooled orders fulfilled | 8/11 | 7/9 |
| equal-weight mean of the two cohort order rates | 11/14 | 4/5 |
| pooled roster with a fulfilled order | 1/3 | 2/5 |

Both sites change.

Should I pool every order within each site, average the two cohort rates equally, or use a person-level measure?

## RP07 · convention-dependent

> Could you give me that same order fulfillment rate for cohort A, just for week 2 this time?

“Order fulfillment rate” supplies a strong definition: fulfilled orders divided by all orders. The earlier referent is unavailable, and South had no orders in this slice. A percentage for South requires a reporting convention.

Open choices include empty-denominator display.

| Interpretation | North | South |
|---|---:|---:|
| ordinary order rate | 0 | undefined |
| policy that assigns zero to no orders | 0 | 0 |

North is zero under either display. Only South changes.

South had no cohort A orders in week 2. Should the report show N/A there or use a designated empty-group value?

## RP08 · underdetermined

> Run that customer-average report for cohort A over weeks 1 through 3 combined.

The request identifies the cohort, combined window and averaging unit. It refers to a previous report without specifying how customers with no orders enter the average, or naming the exact per-customer measure.

Open choices include per-customer quantity, treatment of customers with no orders.

| Interpretation | North | South |
|---|---:|---:|
| equal mean of personal order rates among buyers | 3/8 | 5/9 |
| equal mean of personal order rates, zero for nonbuyers | 1/4 | 1/3 |
| fraction of roster with any success | 1/3 | 2/5 |

Both sites change.

Does the report average each customer’s fulfilled-order fraction, and are customers with no orders excluded or assigned zero?

## RP09 · underdetermined

> Run that customer-average report for cohort A over weeks 1 through 3 combined.

The request identifies the cohort, combined window and averaging unit. It refers to a previous report without specifying how customers with no orders enter the average, or naming the exact per-customer measure.

Open choices include per-customer quantity, treatment of customers with no orders.

| Interpretation | North | South |
|---|---:|---:|
| equal mean of personal order rates among buyers | 3/8 | 5/9 |
| equal mean of personal order rates, zero for nonbuyers | 1/4 | 1/3 |
| fraction of roster with any success | 1/3 | 2/5 |

Both sites change.

Does the report average each customer’s fulfilled-order fraction, and are customers with no orders excluded or assigned zero?

## RP10 · underdetermined

> It's November 9. For cohort B in week 1, run the people metric, one number per site.

“The people metric” identifies a person-based report but supplies neither the exact outcome nor its eligible population. The date and cohort do not define those choices.

Open choices include person-level statistic, eligible people.

| Interpretation | North | South |
|---|---:|---:|
| roster with a fulfilled order | 1/3 | 2/5 |
| buyers with a fulfilled order | 1 | 1 |
| mean of buyer order rates | 1 | 2/3 |

The base can change both sites. The within-person statistic also affects South.

Is the people metric the share of all registered people with any success, the share of buyers with any success, or an average of individual order rates?

## RP11 · determined

> It's November 9. What percentage of people had at least one fulfilled order in week 1 in cohort B?

The request asks what percentage of the specified cohort’s people meet a yes/no condition in the specified week. The public roster enumerates the cohort, including people with no orders. The date or document audience, when supplied, adds no denominator restriction.

| Interpretation | North | South |
|---|---:|---:|
| roster with a fulfilled order | 1/3 | 2/5 |

Restricting the base to people who ordered would change both results, but that restriction needs an additional premise.

## RP12 · underdetermined

> Please switch to cohort B and week 3 for this one. What's the fulfillment figure?

The switch fixes cohort B and week 3. “The fulfillment figure” does not identify the metric being carried forward.

Open choices include unit, statistic and denominator.

| Interpretation | North | South |
|---|---:|---:|
| orders fulfilled | 2/3 | 0 |
| roster with a fulfilled order | 1/3 | 0 |
| buyers with a fulfilled order | 1 | 0 |

North changes. South is zero across these readings.

Which fulfillment figure should I use: the fraction of orders fulfilled, or the fraction of people with a fulfilled order, and with which base?

## RP13 · underdetermined

> Can I have my standard fulfillment figure for cohort A at each site?

Cohort A and one result per site are clear. “My standard” leaves the reporting window and definition unspecified.

Open choices include week or weeks, unit, statistic and denominator.

| Interpretation | North | South |
|---|---:|---:|
| week 1 orders fulfilled | 4/7 | 1 |
| weeks 1–3 orders fulfilled | 2/5 | 5/7 |
| week 1 roster with a fulfilled order | 1/3 | 2/5 |

Both the window and definition can change both sites.

Which weeks and which fulfillment measure does your standard report use?

## RP14 · determined

> The board memo needs cohort B over weeks 1 and 3 together, skipping week 2. What percentage had an order fulfilled?

The grammatical subject of “had an order fulfilled” is cohort B. The roster supplies its members. The combined window means each person can qualify once via week 1 or week 3, including a person with successful orders in both weeks.

| Interpretation | North | South |
|---|---:|---:|
| distinct roster members with any success in week 1 or 3 | 1/2 | 2/5 |

Restricting to ordering customers would give 1 and 2/3, but the prompt gives no such restriction.

## RP15 · determined

> I'm working on the support note now. For cohort A in week 1, what percentage of people had a fulfilled order?

The request asks what percentage of the specified cohort’s people meet a yes/no condition in the specified week. The public roster enumerates the cohort, including people with no orders. The date or document audience, when supplied, adds no denominator restriction.

| Interpretation | North | South |
|---|---:|---:|
| roster with a fulfilled order | 1/3 | 2/5 |

Restricting the base to people who ordered would change both results, but that restriction needs an additional premise.

## RP16 · determined

> For this audit, count every order equally even if several came from the same person. What was fulfillment in week 1 across both cohorts?

Every order counts equally and both cohorts are included. Pooled successful and total orders in week 1 determine the two rates.

| Interpretation | North | South |
|---|---:|---:|
| orders fulfilled | 8/11 | 7/9 |

No unresolved choice. Equal weighting of orders fixes how the cohorts combine.

## RP17 · underdetermined

> What was fulfillment in week 1 across both cohorts? Give me one percentage per site.

Week, cohorts, and sites are clear. “Fulfillment” alone leaves open whether an order or a person contributes to the percentage, and how to combine the cohorts if each is reported as a rate.

Open choices include unit and denominator, pool observations or average cohort rates.

| Interpretation | North | South |
|---|---:|---:|
| pooled orders fulfilled | 8/11 | 7/9 |
| equal-weight mean of the two cohort order rates | 11/14 | 4/5 |
| pooled roster with a fulfilled order | 1/3 | 2/5 |

Both sites change.

Should I pool every order within each site, average the two cohort rates equally, or use a person-level measure?

## RP18 · convention-dependent

> For cohort A in week 2, what's the buyers' success percentage?

“Buyers” suggests people who ordered in the named week. “Success” could be any fulfillment per buyer or the buyer’s personal order rate. These definitions coincide on these data. South has no eligible buyers.

Open choices include buyer success definition (invariant on this slice), empty-denominator display.

| Interpretation | North | South |
|---|---:|---:|
| buyers with at least one success | 0 | undefined |
| mean of buyer order rates | 0 | undefined |
| zero-coded empty group | 0 | 0 |

The definition of success does not distinguish the site outputs here. Only South’s empty-group display changes.

North is zero and South has no buyers. Should South be shown as N/A or with a designated empty-group value?

Frozen JSON SHA-256: `ed760733727bad10492634cacf26d23f39b4b50124819d4a9051eaa622f2af36`.
