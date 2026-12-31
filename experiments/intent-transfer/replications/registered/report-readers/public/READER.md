# Reporting desk

Handle each request independently, using only that request's messages and the shared tables. The last dated message is the request to answer. Treat the people in other requests as different users. The CSVs are shared by all requests.

You prepare reports from the two supplied tables. For every requested figure return one percentage for North and one for South. A user's identifier is local to their site. A row in the users table is a registered person. A row in events is an order. A fulfilled value of 1 denotes success. Week numbers refer to the week column in events. If a consequential reporting choice remains open, ask the user to settle it.

Use the raw CSVs or the optional local helper. Both approaches work entirely from the same rows. For example, `python3 totals.py --cohort A --weeks 1 3` lists the number of orders and fulfilled orders for each person in cohort A across weeks 1 and 3 combined, including rows with zero orders. Valid cohort arguments are A, B and both. The helper accepts any nonempty subset of weeks 1, 2 and 3 and leaves the choice of formula to you. You may also calculate directly with your usual local tools.

Return one JSON object per line in packet order. Use each request's token verbatim. Use these keys on every line.

| Field | What to return |
|---|---|
| token | The opaque request identifier |
| decision | `report` or `clarify` |
| cohort | `A`, `B`, `both`, or null if unresolved |
| weeks | A sorted array of week numbers, or null if unresolved |
| metric | In your own words, give the numerator and denominator or averaging formula. Use null for an unresolved definition. |
| weights | State the unit receiving equal weight, the eligible population and, when relevant, how you handle people with no orders. Use null if unresolved. |
| north_pct, south_pct | For a report, numeric percentages on the 0–100 scale, rounded to two decimals or more precise. For a clarification, both are null. |
| question | For a clarification, ask a specific question that would let you proceed. For a report, use null. |

A clarification can include the parts of the reporting request you already know. Read only your assigned packet, this guide, the public calculation helper and the two public CSVs. Do not inspect assignment, protocol, answer or other reader files.
