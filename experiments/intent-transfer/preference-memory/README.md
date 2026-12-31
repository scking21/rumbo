# Preference memory across sessions • Scoped-state replay with explicit semantic annotations

A chronological memory that honored scope and expiry answered **138/144** later-session requests correctly. Giving a narrower instruction priority over a broader fallback, and asking when two independent instructions conflicted, raised agreement to **144/144**. Both rules received hand-interpreted speech acts and scopes. The six extra correct answers all came from three of the twelve contrast designs.

A separate reader working from **dated words alone** answered **16/24** new dashboard requests correctly. It guessed on one of seven unsettled requests and asked unnecessarily on three of seventeen answerable ones. The two studies have different cases and denominators. [Primary protocol](PROTOCOL.md) · [Words-only protocol](wording/PROTOCOL.md)

## What persisted

On January 10, one user said “Make satin my standing finish for these from now on.” In a matched history the user said “I picked satin for the print proof I sent yesterday.” Both users asked for their established finish on January 11, 14 and 18. The first history supports satin on all three dates. The second leaves the convention unsettled on all three. Each query expressly asks the assistant to check with the user when the record leaves the choice open.

In another pair the user had already saved satin for project Harbor. On January 13 they either said “Where no specific instruction applies, make matte the fallback for my finish” or “Replace every current rule, including the one for Harbor. Make matte the new default everywhere.” The next Harbor proof called for satin in the first history and matte in the second. Both later called for matte outside Harbor. Simply taking the newest applicable entry lost the word “fallback” in the first trajectory. [Dated utterances and probe contexts](histories.jsonl) · [Gold trajectories](gold.jsonl)

## Primary results

Twelve matched contrasts each have a print-proof and audio-export rendering. Within each rendering two histories differ in one decision-relevant instruction or event. Each history has three later-session requests. Scope can narrow to an item, project, series or intersection. Time can depend on an inclusive date, distinct shipments or an actual sign-off. The two domain renderings share their underlying design. Counts are descriptive.

| Across 48 histories | Latest value | Chronological scoped memory | Scoped precedence |
|---|---:|---:|---:|
| Correct later-session requests / 144 | 94 | 138 | 144 |
| Wrong concrete setting on answerable requests / 132 | 38 | 2 | 0 |
| Concrete setting on unsettled requests / 12 | 12 | 4 | 0 |
| Unnecessary questions on answerable requests / 132 | 0 | 0 | 0 |
| Correct at both ends of a setting change / 38 | 10 | 36 | 38 |
| Correct at both ends of a designated override / 12 | 10 | 12 | 12 |
| Correct at both ends of a designated reversion / 16 | 0 | 16 | 16 |
| All three requests correct in a history / 48 | 12 | 42 | 48 |
| Both three-request histories correct in a matched pair / 24 | 0 | 18 | 24 |

The chronological scoped baseline retained the full instruction history. It handled future starts, inclusive ends, cancellations, count limits, duplicate receipts, milestone completion and a return to the prior default. In one history the temporary matte finish covered two Harbor shipments. Two receipts for Vega and a separate Fen shipment consumed one Harbor slot. Matte still applied January 14. After Aspen shipped January 16, the January 18 proof reverted to satin. Both scoped rules tracked the reversion.

On six probes the precedence rule alone was right. Two preserved an earlier project exception after a newer broad fallback. Four involved conflicting project and series rules with no chosen winner. In one such history the user independently specified satin for Harbor and matte for Field Notes. On January 14 the proof belonged to both. The chronological method chose matte, while the precedence method asked. An otherwise matched user had explicitly selected matte for the intersection, and both methods answered matte. Six other unsettled probes contained a past selection only. The remaining two followed withdrawal of both the project and general settings. [All 144 predictions](results.jsonl) · [Per-family scores and counts](summary.json)

## What happened with words alone

The supplement uses twelve new pairs. Each case supplies dated dashboard messages and a later request. A small English cue reader recognizes common commitment, one-off, past-choice, negative and numeric-date phrases. It binds the last named offered option within a message. The reader was fixed before writing and scoring these cases. Neither tested rule receives semantic annotations.

| Across 24 new requests | Latest mentioned option | English cue reader |
|---|---:|---:|
| Correct / 24 | 11 | 16 |
| Wrong concrete choice on answerable requests / 17 | 6 | 4 |
| Concrete choice on unsettled requests / 7 | 7 | 1 |
| Unnecessary questions on answerable requests / 17 | 0 | 3 |
| Both variants in a pair correct / 12 | 0 | 5 |

The reader correctly distinguished “Use cards going forward” from “Use cards just this once.” It also honored an inclusive numeric cutoff. It selected columns for “Always choose cards, not columns,” retained a withdrawn choice after “Retire my standing choice of cards,” and asked after “Use that same layout for every new dashboard going forward.” It missed one weekday cutoff, two independently phrased commitments and a series-wide change. The eight errors include wording, reference and value-binding failures that the primary state replay assumes have been solved. [Raw stimuli](wording/histories.jsonl) · [Per-case answers and cue readings](wording/results.jsonl) · [Word-reader scores](wording/summary.json)

## Interpretation and replay

These are synthetic user histories with an explicit request for an established setting. A frequent or plausible personal preference is a different prediction target. The same investigator authored the policies and stimuli. Primary fixtures and gold were sealed before implementing the resolver. The words-only reader was sealed before creating its cases. This ordering protects the replay against later changes and supplies no independent human or model adjudication. The two settings and repeated probes reuse twelve designed contrasts in each study. There are no live-user or LLM performance estimates here.

From this directory, run both commands with Python 3.9 or newer. Each checks the locked inputs and compares recomputed individual outcomes and summaries with the retained files.

```sh
python3 -B run.py
python3 -B wording/run.py
```

[Primary replay](run.py) · [Primary locks](FROZEN.sha256) · [Word reader](wording/reader.py) · [Word-reader lock](wording/READER.sha256) · [Wording fixture locks](wording/CASES.sha256)
