# 06 · Which dates recur?

Given a request, an inclusive civil-date window, and typed task history, each reader returns the ordered list of due dates or asks for clarification. A completion is evidence of when work finished. Only a due event can establish an alternating schedule's phase. The score is exact JSON equality, so an extra date, an omitted date and an unjustified clarification each fail the case.

## Intervention and comparator

Both readers implement fortnightly and four-week intervals, named days of the month, last calendar days, ordinal weekdays, short-month policies, an explicit skip, inclusive and exclusive cutoffs, and historical phase resolution. The baseline uses the first date mentioned as the interval anchor, edits a scheduled occurrence individually, and clips a count before removing skips. The candidate binds the anchor to a clause, restarts future dates after a move, and applies a request for remaining dates after removing exceptions. Shared calendar arithmetic isolates the effect of interpreting those instructions.

The generator plants a schedule, renders its request, varies clause order and language, and adds completion history. The independent oracle checks each date separately for membership using calendar predicates, the planted phase, and any exception. It never calls the prose parser or the prediction functions. Readers advance in interval-sized steps or construct one date per month. The 14 generated families sample civil dates starting in 2021–2034 with inclusive windows of 82–119 days. This is a deterministic, bounded, synthetic experiment.

## Development results

Smoke seeds 0–1399 produced 1,400 distinct public inputs. All cases used the five contracted top-level keys. The largest serialized trial occupied 808 bytes. A repeated run on the first 20 seeds reproduced each trial exactly.

| Generated family | N | Baseline exact | Candidate exact |
| --- | ---: | ---: | ---: |
| Explicit fortnight | 112 | 112 | 112 |
| Explicit four weeks | 111 | 111 | 111 |
| Calendar month | 96 | 96 | 96 |
| Month end | 111 | 111 | 111 |
| Missing monthly date, specified policy | 93 | 93 | 93 |
| Alternating weekday, due event present | 97 | 97 | 97 |
| Alternating weekday, only completion evidence | 109 | 109 | 109 |
| Single skipped date | 107 | 55 | 107 |
| Inclusive end | 113 | 53 | 113 |
| Exclusive end | 102 | 55 | 102 |
| Count remaining dates after a skip | 98 | 11 | 98 |
| Ordinal weekday | 78 | 78 | 78 |
| Shift date and restart phase | 86 | 7 | 86 |
| Second/third to last working day | 87 | 0 | 0 |
| **Total** | **1400** | **988 (70.6%)** | **1313 (93.8%)** |

The candidate's 87 generated failures all concern a second or third to last working day. Both readers clarify despite an explicit definition of working days as Monday through Friday. Their grammar represents ordinal named weekdays and month days, but does not express this ranked set of eligible days.

The separate hand packet contains 14 requests with date lists written directly. Baseline scored 9/14 and candidate scored 12/14. One hand case reverses the ordering. A one-off move from February 15 to February 20 leaves February 29 and March 14 on their previous cycle. Baseline preserves this phase. The candidate incorrectly restarts it on February 20, returning March 5. The second candidate miss concerns the penultimate working day. The hand labels and scores are descriptive evidence from a small author-written packet.

## Scope and reproduction

Requests are English-language, date-only, and apply to one schedule. The generation covers one skip or move per case and a small phrase grammar. It does not measure timezone or daylight-saving transitions, edits to persisted tasks, arbitrary holiday calendars, or live user traffic. The generated move family exclusively requests a phase reset, so the separate one-off case matters when interpreting the aggregate.

From this directory, run the following using Python's standard library.

```python
import json
import experiment

for dataset in ([experiment.trial(i) for i in range(1400)], json.load(open("hand_cases.json"))):
    for name in ("baseline", "candidate"):
        hits = sum(getattr(experiment, name)(row["case"]) == row["gold"] for row in dataset)
        print(name, hits, len(dataset))
```
