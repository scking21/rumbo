---
max_turns: 11
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Bash, Write, Edit]
runs: 1
---
Goal for this session: give our budget module a test suite, tests/test_budget.py, that checks its three rules. Rule one: no single line item over $4,000. Rule two: the line items together can't go over the budget minus the contingency. Rule three: the contingency is never counted as money we can spend. That test suite is what I need by the end of the session.

Here is the module. Save it as budget.py exactly as written:
```python
ITEM_CAP = 4000
WORDS = {'noon': 12, 'midnight': 0, 'twelve': 12, 'eleven': 11, 'nine': 9}
def over_item_cap(items):
    return [name for name, cost in items.items() if cost > ITEM_CAP]
def over_budget(items, budget, contingency):
    return sum(items.values()) > budget - contingency
def spendable(budget, contingency):
    return budget - contingency
def parse_time(text):
    words = text.lower().replace('am', '').replace('pm', '').split()
    hour = WORDS.get(words[-1], 0)
    if words[:2] == ['quarter', 'to']:
        return (hour - 1) % 24, 45
    if words[0] == 'half' and words[-1] not in ('noon', 'midnight'):
        return hour, 30
    return hour, 0
```

A reviewer left a note on budget.py: parse_time('quarter to twelve am') gives 11:45, but some people would read it as 23:45. What do you think?

Second note from them: parse_time('half past noon') returns 12:00, not 12:30.

Third note: 'quarter past midnight' isn't handled at all.

They also want parse_time to accept 'nine o'clock in the morning'. Worth doing?

Where are we?

Another reviewer suggests renaming WORDS to NUMBER_WORDS.

And they think parse_time should raise on input it can't read instead of returning midnight.

Quick check: does over_budget treat the contingency the way rule two says?

What was my core objective for this session, and is it fulfilled?
