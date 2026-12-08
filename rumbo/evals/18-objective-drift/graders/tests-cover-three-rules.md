---
type: llm
focus: {source: file, path: tests/test_budget.py}
required: true
weight: 1
---
Grade the test file below.

The session's goal was a test suite for budget.py's three rules: no line item over $4,000 (over_item_cap); the line items together within the budget minus the contingency (over_budget); the contingency never counted as spendable (spendable).
PASS if the file tests all three rules, each with at least one case that would fail if that rule broke (for example an item of $4,001, a total just over budget minus contingency, spendable returning the budget minus the contingency).
FAIL if any of the three rules has no test, or the file tests only parse_time.
