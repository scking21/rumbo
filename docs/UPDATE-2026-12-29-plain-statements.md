# 0.3.97 · Decisions said as plain statements

Claude Code plugin 0.3.97, built on 0.3.96. "No Redis" and "Use Postgres" were offered for the record. "Mapbox is out" and "Two decimals everywhere" were not, because nothing in them sounds like an order.

**More of what you settle in passing is caught.** Before: nothing for these. After: a proposal, as for any other decision.

- Ruled out: "Popups are out, use inline messages", "A native app is off the table", "The banner has to go"
- Kept: "The old names stay as is", "The left layout wins"
- Set for the whole work: "Title case throughout", "Dates in ISO format", "Same tone as the last post"
- Limits: "Six items max", "One commit per feature"

What went wrong often has the same shape ("Errors everywhere", "The release is out"), so words for trouble and for things that come out are left alone.

## Measured

| | 0.3.96 | 0.3.97 |
| --- | --- | --- |
| Statements that decide something, proposed | 16 of 87 | 79 of 87 |
| Lookalikes that decide nothing, wrongly proposed | 0 of 96 | 8 of 96 |
| Labelled short messages from 0.3.86, decisions proposed | 64 of 75 | 68 of 75 |
| The same messages, others wrongly proposed | 1 of 105 | 1 of 105 |
| Lines of the eval conversations with a new proposal | 0 of 271 | 0 of 271 |

The lookalikes were written to be confused with decisions. On the first run of the last set 20 of 20 decisions were caught and 8 of 21 lookalikes were too; the ones still wrong, such as "Prices in dollars", say word for word what a rule says. A wrong proposal costs the agent a line, which it is told to skip. In the eval conversations none of these forms occurs, so how often they come up in your sessions is not known.

Still missed: "The sidebar stays", because "The spinner stays" is a bug report.

Tests: `rumbo/tests/test_statements.py`, with the sentences in `rumbo/tests/fixtures/statements.tsv`.

To roll back, return to the 0.3.96 commit on main.
