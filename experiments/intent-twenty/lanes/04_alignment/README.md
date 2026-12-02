# Parallel assignments

Given a handoff request and two shuffled catalogs, assign tickets to people only when the request identifies a unique relation. Return all ticket-owner pairs in lexical order. Ask for clarification when a stated one-to-one mapping has unequal lengths, a split has unspecified pairings, or the request leaves shared versus individual ownership open. This conservative interpretation of a bare list handoff is a task convention.

The generator samples an assignment plan and renders lists of two to five tickets and two to four owners, along with unmentioned directory entries. Its oracle derives the relation or the missing information from that plan. The two readers independently receive only the request and catalogs. Both resolve whole catalog names, reuse clauses when each identifies one owner and one ticket, and recognize familiar shared-ownership language. The baseline otherwise zips by mention order and treats “both” as a sharing cue. The candidate distinguishes the scope of “both,” orders by explicit direction, resolves former/latter references, and recognizes more clause boundaries. Exact JSON equality scores the whole relation or clarification reason.

## Evaluation

Development seeds 0–63 yielded 38/64 exact for the baseline and 54/64 for the candidate. In the separate smoke run on seeds 200–1399, every trial repeated identically, and all 1,200 request strings were distinct.

| Smoke family | Cases | Baseline exact | Candidate exact |
| --- | ---: | ---: | ---: |
| Respectively and ordered lists | 132 | 132 | 132 |
| Shared coverage | 120 | 120 | 120 |
| Explicit crossed assignments | 109 | 66 | 109 |
| Unequal list lengths | 117 | 117 | 117 |
| Unspecified one-to-one pairings | 110 | 0 | 110 |
| Unspecified distribution | 114 | 0 | 114 |
| Reverse list order | 125 | 0 | 125 |
| Ordinal references | 129 | 64 | 129 |
| Alternative ordering idioms | 125 | 42 | 101 |
| Availability constraints | 119 | 64 | 0 |
| **Total** | **1,200** | **605** | **1,057** |

Run `python hand_check.py` for eight separately written, hand-labeled requests with unseen catalog entries. The baseline gets five right and the candidate gets six. The candidate misses “each take one from” and “following the names as printed.”

The availability family encodes a unique morning/afternoon pairing through working hours. The candidate has no time-constraint reasoning and requests clarification. The proximity baseline gets 64 right because list order happens to match availability. The candidate also misses the two-fingers-on-rosters idiom. These finite English templates use distinct, nonoverlapping catalog names and omit edits, negated assignments, ties and open-ended delegation. Accuracy measures the sampled templates and the stated ambiguity convention. The smoke sample shares templates with development.
