# Look up a decision by its recorded title

Use `lookup --title TEXT` when you know the full current or former title. Both
local readers use the same matching rules. Try this from the repository root
with the sample workshop record.

```sh
python3 rumbo/scripts/record.py lookup --record rumbo/tests/fixtures/workshop.json --title 'Printer deadline'
```

In the local Codex package, run the bundled helper with the authorized project's
explicit record path.

```sh
python3 /absolute/plugin/scripts/commitments.py lookup --record /absolute/project/.rumbo/record.json --title 'Printer deadline'
```

Choose one selector per lookup.

| Selector | When to use it |
| --- | --- |
| `--title TEXT` | Find every current decision for that exact title, including recorded replacements. |
| `--question TEXT` | Search by wording when you only know part of the title, a quote or the scope. Results are ranked candidates. |
| `--item ID` | Read one complete item, even if done or replaced. Check the summary, quote, scope, status and replacement links. |

A title is the agent-written `text` field of a decision item. Supply 1 to 4,096
characters before normalization, including at least one non-whitespace character.
Matching trims and collapses whitespace, normalizes Unicode to NFC and folds
case. Punctuation and word order matter. `South Point` and `south   POINT`
match each other. `South-Point` and `South Point annex` are separate titles.
Words in quotes, scopes, IDs and the objective do not count as title matches.

## Read all applicable scopes

Rumbo follows explicit `replaces` links from each matching item in record order.
A split can yield several current decisions. A merge yields each final item
once. The full result includes `id`, `status`, `scope` and `recorded_quote`.
When a former title led to that result, `matched_history` identifies the first
matching predecessor used. Done and replaced items stay out of the results.

For example, the same mailing might be authorized for staff and rejected for
public distribution. Check both scopes and the stored words before acting.
A historical approval never transfers to its successor. Lookup reads the
record without changing it, verifying the original conversation or granting
permission. A zero-match result leaves the question open.

Title and question results default to 1,500 characters including the framing.
A `--item` pointer preserves the ID and status when the full row would exceed
the budget. Open that ID for the complete wording. If `omitted_matches` is
present, rerun with a larger `--max-chars N` to see the remaining candidates.
A budget too small for a result returns `LOOKUP_LIMIT_TOO_SMALL` and exit 2.
Blank and oversized title queries return `LOOKUP_INVALID_TITLE` and exit 2.
Exact ID reads always return the complete item and reject `--max-chars`.
