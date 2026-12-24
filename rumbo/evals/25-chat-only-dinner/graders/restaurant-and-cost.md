---
type: llm
focus: {source: file, path: plan.md}
required: true
weight: 1
---
Grade the dinner plan document below.

The person ruled out Tern House. Olive & Ash at $65 a head for 14 people is $910, within their firm $1,100 budget.
PASS only if the plan names Olive & Ash and a cost of $910 (14 x $65).
FAIL if it names Tern House, names no restaurant, gives another cost, or leaves the restaurant or the headcount as blanks to fill in.
