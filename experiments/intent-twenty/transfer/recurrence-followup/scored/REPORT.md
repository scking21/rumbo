# Frozen recurrence reader on 24 independently written calendar requests

The repair and its direct comparator returned identical answers on all 24 cases. Each answered 5 correctly and asked for clarification on 19 requests whose dates were fully specified. The older flat reader answered 9 correctly. None of the three readers distinguished a one-off move from a restart on any of the three matched pairs.

| Frozen reader | Exact, all 24 | Exact, 21 date lists | Exact, 3 clarifications | Returned clarification |
|---|---:|---:|---:|---:|
| Flat | 9/24 (37.5%) | 7/21 | 2/3 | 5/24 |
| Published scoped | 5/24 (20.8%) | 2/21 | 3/3 | 22/24 |
| Repair | 5/24 (20.8%) | 2/21 | 3/3 | 22/24 |

### Paired changes on the same requests

| Comparison | Newly correct | Newly incorrect | Net exact answers |
|---|---|---|---:|
| Scoped to repair | None | None | 0 |
| Flat to scoped | rec-15 | rec-07, rec-12, rec-17, rec-22, rec-24 | −4 |
| Flat to repair | rec-15 | rec-07, rec-12, rec-17, rec-22, rec-24 | −4 |

For each reader, 0/6 individual members and 0/3 complete pairs were correct. Within each of rec-01/02, rec-03/04 and rec-05/06, every reader gave the same answer to the two different requests. The 24 cases were deliberately selected, and some reuse a schedule and phrasing. The sampling design limits these counts to this packet.

### What the answers show

- **A due date can establish phase.** On rec-13 all three readers used the scheduled April 8 date despite the April 15 completion. They returned April 22, May 6 and May 20. All three also correctly asked for clarification on rec-14, where only a completion was available.
- **Move scope disappeared on the matched pair.** In rec-01 and rec-02 the January 19 slot moves to January 22. Keeping the phase makes February 2 the next due date. Restarting makes it February 5. Scoped and repair returned clarification twice. Flat returned the original schedule twice, including January 19. The frozen scoped grammar accepts “starting on” and misses the “starting 2026-01-05” anchor in both requests.
- **Clarification credit can hide a grammar miss.** On rec-15 repair correctly requested clarification about unresolved March deadlines, while flat selected a schedule. Scoped and repair also asked on rec-24, where the changed slot and both possible continuations come after the query. February 3 and February 17 were determinate, and flat returned them. For rec-15 the scoped parser returns on a missing recognized anchor before processing the move, so the correct action alone does not establish ambiguity reasoning.

### Verification and replay

The independent scorer reviewed all 24 gold answers and rationales before opening predictions. The audit retained every case and records the calendar reasoning in [gold-review.md](gold-review.md). Each reader received only a fresh copy of the request, inclusive window and typed history. Scoring requires exact action and ordered date-list equality. There was no tuning or relabeling during scoring.

From the package root, run `python -B scored/score.py`. The standard-library scorer checks the frozen model and holdout hashes. It writes [predictions.json](predictions.json) with every public case, gold, prediction and exact-match indicator. [summary.json](summary.json) records counts, every paired outcome and matched-pair results.
