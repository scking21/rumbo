# 07 · Which activities can start now?

Four requested activities in an event, publishing, shipping or gallery workflow share a shuffled log of numbered updates. The user specifies the completion gates. A cancellation, an unknown state and a missing confirmation can each prevent a start. A later numbered update can reopen work or revoke a previous completion. Selecting an activity for this batch cannot satisfy another activity's gate. The exact answer is a sorted list of eligible activity names, including an empty list when necessary.

## Methods

Both readers reconcile the latest update for each activity, check that the requested target is queued, and extract the same target and prerequisite clause. The comparator counts confirmed prerequisites for a stated quorum, checks any completion when it sees a choice, and otherwise requires all listed completions. The candidate parses nested conjunctions and alternatives, recognizes prefix quorums, and defers an activity when it cannot parse the clause. Both use only the public requests and log.

The generator sets a private status snapshot and records each target's minimal sufficient sets. The oracle checks whether any sufficient set is contained in the completed snapshot. The subsequent public log can include stale reports and arrives out of order. Thirteen equally sampled families vary the structure and size of the gate, missing records, changed or canceled status, timing of dependent work, and independent activities. The text renderer and the private sufficient sets share a case specification.

## Development evaluation

The following exact-set scores use seeds 0–3999. All 4,000 public inputs were distinct. After removing every activity name, the entire update log and request order, 2,828 distinct collections of request wordings remained. The gold selected zero through four activities, including 832 cases with none eligible.

| Family | Cases | Comparator exact | Candidate exact |
| --- | ---: | ---: | ---: |
| Mandatory prerequisite plus a choice | 325 | 176 | 325 |
| Single completion or a required group | 303 | 215 | 303 |
| Quorum specified in a follow-up sentence | 284 | 284 | 147 |
| Ten other families | 3,088 | 3,088 | 3,088 |
| Total | 4,000 | 3,763 (94.08%) | 3,863 (96.58%) |

Run `python -B handcheck.py` for 14 independently worded decisions with explicit answers. The comparator scores 12/14. It starts packing with only inspection complete when the user requires labeling plus inspection or sealing. The candidate scores 13/14. It defers packing when two of three confirmations exist and the user puts “two completions suffice” in a second sentence.

These are deterministic readers of a small quoted-name grammar. The experiment does not model open-ended reference resolution, conflicting user instructions, resource contention, or actual execution. A follow-up quorum is the only wording shift here, and both the aggregate difference and the cost of deferring eligible work depend on the deployment mix. Authored by the dependency-lane research agent.
