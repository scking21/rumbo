# Testing a narrower check on a second unseen challenge

The first parameter-aware helper detected wrong dimensions, but also withheld nine answers the previous helper could report. A revised rule kept the previous decision unless it found positive evidence of an incompatible value or relationship. On **28 new questions**, the narrower rule kept all **13** valid direct answers and cut unsupported direct reports from **12 to 7** against the previous v2 helper. It matched the author's full judgment on **21/28**, compared with **16/28** for v2 and **18/28** for the first parameter-aware rule. [Frozen protocol](PROTOCOL.md) · [Paired decisions](evidence/summary.json)

## What the comparison holds fixed

A fresh writer, working without the earlier questions, code or results, created 28 new situations in ten groups of related reasoning demands. These involve 30 current records. Every stored quotation equals a complete user turn. All four product arms found the exact current and historical IDs and returned faithful quotations on every case. The only scored difference on this new set was the choice to report or seek review. The answer key contains 13 reports, 12 reviews and three no-matches. The two earlier cohorts informed the revision. Only this new cohort measures prospective transfer. [Writer's methods and groups](holdout2/README.md) · [All new records](holdout2/cases.json) · [Key](holdout2/gold.json)

| Reader | Joint matches | Correct direct reports / 13 settled | Unsupported direct reports / 15 unsettled or absent | Unnecessary reviews / 13 settled |
|---|---:|---:|---:|---:|
| Previous v2 | 16/28 | 13 | 12 | 0 |
| Broad temporal/amount comparator | 15/28 | 11 | 11 | 2 |
| First parameter-aware rule | 18/28 | 6 | 3 | 7 |
| Narrow veto | 21/28 | 13 | 7 | 0 |

The new rule gained five cases and lost zero against v2. It gained six and lost zero against the broad comparator. Against the first parameter-aware rule it regained seven settled answers, including a baker's dozen, an exact-ID choice of the latter option and a weekday described through a calendar. It also changed four correct requests for review into unsupported reports. A previous decision can be preserved for the wrong underlying reason. An accepted packet proves that the helper has found a quote, while a reader still needs to interpret what the quote answers. [Every disagreement](evidence/summary.json) · [Individual judgments](evidence/judgments.json)

## Seven unsupported reports

| Question asked about | Value the human actually supplied |
|---|---|
| Frequency of the kiln witness run | Occupancy of the test bay for two nights |
| Monthly price of the modem | 90 gigabytes a month |
| Attendance required for a valid meeting | Four yes votes to accept a design |
| Wait before varnishing the tide board | A two-day wait before lettering it |
| Delivery date for a canvas shipment | Collection on 6 May |
| Allocation for cleaning the chapel organ | 320 pounds for tuning it |
| Encoded bit rate for an audio transfer | Forty-eight thousand samples per second |

The new rule did catch a date offered for a clock time, recurrence offered for the duration of one briefing, a unit price offered for an order quantity, a spreading rate offered for a travel speed, and relative humidity offered for temperature. Seven other confusions remained. Simple unit words cannot consistently determine the counted population, which action an amount belongs to, or the numerator of a rate. [Complete user wording](holdout2/cases.json) · [All seven misses](evidence/profile.json)

## Retrospective performance

| Cohort already seen during design | Previous v2 | Broad comparator | First parameter rule | Narrow veto |
|---|---:|---:|---:|---:|
| First challenge, 40 | 21 | 20 | 20 | 26 |
| Original public follow-up, 24 | 20 | 20 | 18 | 21 |

On the first challenge the veto gained seven cases and lost two versus v2. It still withheld the legitimate “alternate Tuesdays” and baker's-dozen instructions there. On the original 24, it fixed the weekday/clock error and retained the 20 earlier passes. These retrospective findings and the 28-case prospective result are reported separately. In particular, the first corpus includes sentence excerpts inside longer turns, while the second required complete-turn equality. Pooling the denominators would obscure that difference. [Results by cohort](evidence/profile.json)

## Reproduce

The new case file and key were sealed independently. The code and protocol freeze was announced before either was opened. The narrow veto runs in the normal local lookup command on the same original product commit and receives the same caller-supplied subject and explicit source as the other helpers. Four locally built product variants each ran through the source CLI and packaged Codex CLI, for 736 returns across 92 cases. The two surfaces produced identical packets on all 368 case/arm comparisons. Re-executing the three frozen comparators on the two older cohorts reproduced their 384 original packets exactly. All 30 selected upstream lookup, adapter and handoff checks passed on the narrow-veto patch. [Source and package audit](evidence/raw-audit.json) · [Upstream checks](evidence/upstream.json) · [Complete patch from the original product commit](veto.patch)

Keep this directory immediately below the [first study](../README.md), which supplies the frozen original product sources, package builder and the previous independent raw-event auditor. The primary replay requires Python with the `tarfile` data extraction filter and Git. It runs offline on temporary projects.

```sh
sha256sum -c SHA256SUMS
python3 -B replay_transfer.py --verify evidence
python3 -B audit_transfer.py --out /tmp/rumbo-veto-audit.json
python3 -B replay_transfer.py --out /tmp/rumbo-veto-replay
python3 -B check_repeatability.py --out /tmp/rumbo-veto-repeatability.json
python3 -B replay_transfer.py --print-patch > /tmp/rumbo-veto.patch
cmp /tmp/rumbo-veto.patch veto.patch
```

An independent full rebuild repeated all 736 packets and all four package fingerprints, with identical per-case scores. [Rebuild receipts](evidence/repeatability.json)
