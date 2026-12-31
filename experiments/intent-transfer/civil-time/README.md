# Which clock should a reminder follow?

On 34 held-out instructions, an evidence-sensitive scheduler returned the correct UTC instant or asked for the right missing fact **30 times**. A zone-aware scheduler using conventional defaults did so **22 times**, and a scheduler using the reference day's fixed offset did so **16 times**. The evidence-sensitive scheduler asked the correct question on all 10 unresolved instructions. On the 24 with a unique answer, it scheduled 20 correctly, chose one wrong instant and asked three unnecessary questions. [Case results](trials.jsonl) · [Counts](results.json)

## Where the decisions differ

- In Newfoundland, “this time tomorrow” from 09:00 on March 8, 2025 means 11:30 UTC the next day. A 24-hour countdown from the same reference ends at 12:30 UTC. Both are unambiguous. The half-hour base offset and the clock change both matter. H01–H02. [Holdout inputs](holdout-cases.jsonl) · [Checked answers](holdout-key.jsonl)
- During the autumn clock change on the Chatham Islands, 03:15 occurred at both 13:30 and 14:30 UTC on April 5. The unresolved instruction warrants a fold question. “Choose the later instance” selects 14:30 UTC. H12–H13. [UTC candidates from libc](trials.jsonl)
- When traveling from Kiritimati to Vancouver, 08:00 on the departure calendar’s tomorrow and 08:00 on the arrival calendar’s tomorrow meant 18:00 and 15:00 UTC respectively on July 1. The departure and arrival local dates differed by one day. In the Kiritimati to Honolulu control, the two local dates also differed, yet both calendars selected 18:00 UTC. Asking which calendar applies would delay the single reminder without changing it. H20–H22, H25. [Case inputs and context](holdout-cases.jsonl)
- With only the arrival zone known, a departure-time instruction needs the origin zone, a destination-time instruction has a unique answer, and an elapsed timer needs neither zone. An unspecified local calendar calls for an anchor question, after which the origin might be irrelevant. H27–H30. [Expected decisions](holdout-key.jsonl)

## Public text and annotated timing

Each policy received the same public text reader or the same independently scored intent annotation. Both tracks received the same trusted reference instant and location fields. The zone-aware default already handles explicit duration, named calendar roles, fold choice and gap replacement. Its default choices are departure, the first occurrence of a repeated time and the pre-transition offset for a nonexistent time. The candidate also tests both possible UTC folds by round-tripping through the chosen zone. It asks on unresolved choices and checks whether two travel calendars would yield the same one-shot outcome. [Frozen protocol](PROTOCOL.md) · [Policies](policy.py)

| Holdout input | Method | Exact / 34 | Wrong instant¹ | Guessed² | Asked unnecessarily¹ | Wrong question² |
|---|---|---:|---:|---:|---:|---:|
| Public text | Fixed offset | 16 | 9 | 7 | 1 | 1 |
| Public text | Zone-aware default | 22 | 3 | 7 | 1 | 1 |
| Public text | Evidence-sensitive | **30** | 1 | 0 | 3 | 0 |
| Annotated intent | Fixed offset | 19 | 7 | 7 | 0 | 1 |
| Annotated intent | Zone-aware default | 26 | 0 | 7 | 0 | 1 |
| Annotated intent | Evidence-sensitive | **34** | 0 | 0 | 0 | 0 |

¹ Among 24 instructions with a unique instant. ² Among 10 instructions needing a specific question. Scoring requires exact UTC minutes or the correct missing decision. The 22 development instructions yielded 12, 18 and 22 exact actions respectively on both tracks. The public reader extracted every intent field correctly on 22/22 development and 30/34 holdout instructions. The 10 holdout zone names were absent from development. The primary evidence contains 47 civil wall-time probes across 56 instructions. [Aggregate results](results.json) · [Row-level outcomes and candidate UTC instants](trials.jsonl)

The four parser failures show what the annotated score leaves out. The reader missed “after the clocks have gone back” (H07), “36-hour timer” (H19), and the explicit city in “by the clocks in Vancouver” (H23), causing three avoidable questions. It misread “even if that is not 24 hours away” as a duration on H24 and scheduled 11:00 UTC instead of 15:00 UTC. The semantic annotation resolves each of those examples. [Public instructions](holdout-cases.jsonl) · [Parser outputs](trials.jsonl)

## Historical rule changes

A separate, subsequent timing-only sweep enumerated every offset change listed by `zdump` in the 14 pinned zones from 1990 through 2025. There were 696 changes, including 72 half-hour changes and Kiritimati’s 24-hour date-line shift. For each change the sweep tested an unresolved midpoint of the gap or fold, an explicit resolution, a 24-hour duration and a unique clock time a week earlier. All three policies got the 1,392 elapsed and ordinary controls right. Both zone-aware policies also got all 696 explicit resolutions right. The evidence-sensitive policy asked on all 696 unspecified transitions, while the default committed on each. The counts are a census of these rule changes under the study’s clarification policy, with related probes per transition. [Summary](transition-results.json) · [All 2,784 probes and outputs](transition-trials.csv.gz) · [Generator](sweep.py)

## Connection to Rumbo

Rumbo’s earlier work reads overnight windows, clock ranges and durations stated in the user’s words. Its `fits_window` evaluator adds 1,440 clock minutes when the window ends the next day. The read-only probe ran the actual evaluator on a 22:00–06:00 window in New York. It accepted a 480-minute load both on an ordinary July night and over the March change, where only 420 minutes elapsed. It rejected a 510-minute load both on an ordinary July night and over the November change, where 540 minutes elapsed. The check receives clock strings and a next-day flag. Distinguishing a calendar commitment from an elapsed-duration commitment would require the additional intent and zone evidence studied here. [Earlier overnight work](../../../docs/UPDATE-2026-11-03-math.md) · [Earlier clock-range study](../../../docs/UPDATE-2026-11-25-time-ranges.md) · [Source-span study](../../../docs/UPDATE-2026-11-29-spans.md) · [Evaluator](../../../rumbo/scripts/record.py) · [Probe inputs and outputs](results.json)

## Evidence and replay

The researcher wrote the expected UTC instants or missing decisions and local target labels in the keys. A second conversion implementation used libc to display each UTC minute across a ±18-hour interval and collected all readings matching the local target. It independently checked the target date and elapsed arithmetic. The scheduler used Python `zoneinfo` and the same archived zone bytes. The forward scan checks temporal conversion. Intent annotations and prompt authorship share a researcher. [Independent verifier](audit.py) · [Development inputs](development-cases.jsonl) · [Development key](development-key.jsonl) · [Holdout inputs](holdout-cases.jsonl) · [Holdout key](holdout-key.jsonl)

Replay from this directory using Python 3.11 or later on a Unix system with libc time-zone support and `zdump -V`. Python 3.12.14, glibc 2.41 and Debian tzdata 2026c-0+deb13u1 produced the recorded evidence. Replay verifies the pre-holdout checksums, archived TZif checksums, cases, summary, historical trials and product source digest. It creates a temporary TZif directory and writes regenerated results only when passed `--write`. The archive includes all required public-domain IANA TZif bytes. [Frozen policy and development checksums](freeze.sha256) · [Zone hashes and source](tzdata.json) · [Pinned archive](tzif-2026c.zip) · [Replay](replay.py)

```sh
python -B replay.py
```

These are authored one-shot English instructions with a known reference instant, structured location evidence and minute precision. The researcher froze the policies before authoring the holdout and knew their design. The historical sweep adds independent calendar complexity while reusing four fixed instruction types. Grounding cities in free text, choosing conversationally natural questions, recovering evidence from a real handoff, calendar defaults a user has already authorized, recurring appointments and changing future time-zone rules remain unmeasured. A deployment decision would require testing the public reader and actual handoffs on independently collected instructions.
