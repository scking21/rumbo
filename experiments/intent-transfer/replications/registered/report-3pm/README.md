# Paired reporting and preference carryover

This is an independent synthetic English packet for the 3 p.m. evaluation. The author wrote the histories and gold without reading either prior study's parser, cases, predictions or gold. The only upstream inputs consulted were the raw events and users CSVs. No reporting or preference candidate was run. All cases were fixed before candidate scoring.

Provide CONTEXT.md, the raw events.csv and users.csv, and the 18 cases.jsonl histories to the candidate. Each case has two dated sessions. An ordered array within the earlier session preserves the order of the user's statements. The simulated sessions occur on November 2 and November 9. The event week numbers are independent of the simulated session dates.

The gold.jsonl file contains the expected plan or a specific clarification, its rationale and the exact ratio and percentage for each site. Four clarification cases include both plausible plans and both sites' expected results for each option. Every pair of competing plans produces different answers in at least one site. An undefined site ratio has a null value and a state of undefined. A zero numerator with a nonempty denominator yields a defined zero.

The author.py file records the original authorship inputs. The freeze_gold.py file computes exact fractions from person-level event groupings in the raw tables. The check_sql.py file independently joins the raw tables in SQLite and checks every expected site result against relational aggregates. The packet is a constructed stress test of specified semantics, not an estimate of the prevalence of these reporting conventions in user traffic.
