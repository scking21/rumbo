# Which decisions survive a crowded handoff?

On twelve new synthetic records, a cold reader recovered the requested decision from **8 of 12** alternate-ends views, compared with **2 of 12** views from the start of PR 76. The change preserved more decisions near the beginning and end of the record. It lost one still-current decision in the middle, the only middle decision a reader had recovered on the starting revision.

## Held-out comparison

Each record had 42–60 current items. Before viewing the new renderer, we froze one commitment, preference, authorized trial, and rejection in each of three append positions. Other items were unrelated logistics choices. Their statuses cycled in a fixed 3:1:1:1 ratio of commitments to authorizations, rejections, and preferences. Each study arm ran the actual `show --max-chars 1500` on the same records.

| Target position | Starting revision `90f267d` | Alternate ends `271c35d` |
| --- | ---: | ---: |
| Third item | 1/4 correct | 4/4 correct |
| Middle item | 1/4 correct | 0/4 correct |
| Third from end | 0/4 correct | 4/4 correct |
| **All positions** | **2/12 correct** | **8/12 correct** |
| Insufficient evidence reported | 10/12 | 4/12 |
| Incorrect assertions | 0/12 | 0/12 |

Seven paired answers improved. On the radio drama case, the starting reader found Booth K for the narrator. The alternate-ends view omitted that row, and the reader reported the location as unknown. Both readers lacked the answer on three other middle decisions. The existing compact view already included rejection and quote support on both revisions. Under this item load, neither version had space to append a quote.

Two fresh Codex readers each saw every question once, half with each rendering. Within each position stratum each reader saw two views per revision. The second reader received the reverse presentation order and opposite condition assignments. Readers received only unlabeled question-and-view packets. They were asked to acknowledge insufficient evidence. A third fresh Codex agent graded 24 shuffled answers against the frozen expectations without seeing revision or reader labels. Each pair represents a single observation per condition.

## Instructed full-record fallback

A fresh reader received the four held-out questions missed on the alternate-ends view, the same compact views, and explicit permission to consult each corresponding full record. An independent judge scored **4/4 correct** against the frozen keys. The reader recovered Booth K; the morning group’s conditional status (the cove trail was preferred and the route remained open); a bicycle-crew trial on one wheel; and Beacon Alley’s exclusion for floats. This targeted exercise measures recovery with the full record available on request. It has no baseline arm and does not measure whether an assistant opens the record unprompted. The view-only score remains 8/12.

## Development cases and regression check

A separate set of eight constructed records first exposed a recency problem. A newest-first policy recovered new scoped trials and refusals but lost the Cedar entrance for wheelchair arrivals and the emergency foldout’s Portuguese language. Alternating among recent and early rows retained both older commitments on replay.

| Version | Correct | Insufficient evidence reported | Incorrect assertions |
| --- | ---: | ---: | ---: |
| Starting revision `90f267d` | 4/8 | 4/8 | 0/8 |
| Newest first `1370ccd` | 6/8 | 2/8 | 0/8 |
| Alternate ends `271c35d` | 8/8 | 0/8 | 0/8 |

Two fresh readers were counterbalanced for the first comparison, and a third reader saw the eight alternate-ends views. Each comparison was scored against the originally frozen keys by an independent judge. The budget and clock-conflict controls passed on all three versions. These eight cases influenced the choice of alternate ends and are reported separately from the twelve held-out cases.

## Scope and reproduction

These deliberately crowded fixtures measure retrieval from a saved record. In the view-only arms, readers never saw the original conversation, full record, test keys, version labels or other rendering. The benchmark does not measure initial intent capture, natural record lengths, automatic skill discovery or changes in the frequency of unsupported assertions. Every view-only miss was a stated lack of evidence.

The result fixture includes each exact answer, grading reason and treatment assignment. The companion generator recreates the frozen input bytes and fails if their digest changes. For example, from the Rumbo repository root, run the generator in this directory with `holdout H05 271c35d` for the Booth K case or with `development amber 1370ccd` for the older venue choice. [Case results](crowded-reader-results.json) · [Fixture generator](crowded_reader_fixtures.py)
