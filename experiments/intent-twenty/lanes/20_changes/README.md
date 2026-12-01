# What changed between these two artifacts?

A Codex research agent authored this experiment. The reader compares two revisions of a reading list, dispatch manifest or session roster. A keyed export supplies unique persistent row identifiers and display labels. A plain list supplies labels only. The wording determines what counts as a change.

| The requested comparison | Normalized report |
| --- | --- |
| Which labels appeared or disappeared | One signed addition or removal per label that crossed the boundary between absent and present |
| How many copies were gained or lost | Signed net change in occurrences of each label |
| Which numbered positions changed | Old and new labels at each changed one-based slot |
| What changed for each persistent record | Old and new labels for each changed, added or removed identifier |

Each output is a list of edits sorted by label, position or identifier. A missing side of a row or slot edit is JSON null. An empty list means there were no reportable changes. Exact equality scores the delivered edits. For example, swapping two different labels changes two slots but leaves the copy totals and membership unchanged. An inserted copy of a label can increase its quantity without changing membership. Replacing an ID while retaining its label changes two records.

## Comparison

Both readers implement all four diffs. The baseline recognizes direct instructions such as “match by row ID” or “compare copy counts,” scopes an explicit correction to the current brief, and falls back to a keyed join on tables or net copy counts on lists. The candidate also recognizes indirect descriptions of identity, position, frequency and presence, including “first arrival or final departure” and “wherever the occupant changed.” Each accepts only public evidence.

The generator samples the intended comparison and renders its wording separately. The oracle receives that comparison and scans the actual revisions to derive edits. For keyed tables it matches each row in both directions. For labeled entries it counts by repeated scans. The predictors implement the computation independently using dictionaries, counters and positional alignment. Gold uses the final artifacts, so coincidentally equivalent interpretations receive full credit.

Inputs cover reorders, insertion or loss of a duplicate, renames, an ID exchange that preserves visible labels, compound edits, unchanged artifacts and an empty revision. Wording can be direct, contextual, a correction to a different request, or figurative. The field-wording slice includes all mutations. The other reported slices classify mutations under the remaining wording.

## Development evidence and limits

Run `python evaluate.py` in this directory. On seeds 8800 through 10847 all 2,048 public cases were distinct. The baseline matched 1,406 and the candidate matched 1,965. They matched 199 and 227 of 227 reorder-only controls, 120 and 210 of 210 extra-copy controls, and 133 and 203 of 203 single-renames outside the field-wording slice. Both matched all 207 unchanged controls. In the 361 field-wording cases, the baseline matched 198 and the candidate matched 278. An independent solver cross-check compared all 7,173 applicable case/scope combinations.

The 12 hand-scored examples include four alternative instructions for the same two tables. The baseline matched 8 and the candidate matched 11. Both misread “labels that gained their first tick or lost their last” when an existing label received a second copy. This test covers finite English request templates with unique keys, complete snapshots and exact labels. Slot differences use fixed positions, so inserting an entry can affect every following slot. Real revision analysis can involve minimum edit scripts, fuzzy record linkage, missing keys or user-specific definitions of a move. These are outside the measured task.
