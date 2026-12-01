# Independent audit of lanes 15 through 20

I read the frozen sources and public cases, traced the inputs of both predictors and each reference, and checked the decisions below by hand. The rows call out three separate kinds of evidence: results under the declared benchmark convention, alternative answers supported by the public input, and deliberately changed inputs outside the generator. The spot checks do not estimate error prevalence. Timing figures below come from a separate small local run. The review took place after freeze and made no changes to the implementations.

## Predictor inputs and answer-key isolation

Each lane's `trial` passes only its public case to `baseline` and `candidate`. Neither function receives the seed, family, reference answer or a generator brief. No call from a predictor to its oracle appeared in these six modules. The predictors are hand-coded against the benchmark's known schema and language. In particular, publicly scoring a different wording is a stronger assessment of reading than using new seeds with familiar phrases.

| Lane | How the reference is produced | Shared machinery or convention |
| --- | --- | --- |
| 15 CSV | `make_trial` shapes the pre-serialization source records using the intended order and value rule. | The readers share the CSV parser/writer. The scorer parses their exports again and compares the ordered cells, which intentionally makes equivalent quote styles interchangeable. The oracle and readers do not share a layout interpreter. |
| 16 historical decisions | `_build` assigns the desired issued record or clarification from the constructed scenario. | Both readers share the date parser and same-notice revision resolver. The candidate filters the event stream by knowledge date before handing it to that resolver. The reference does not replay the public register, so a mistaken scenario assumption could survive independence of code. |
| 17 deployment trade-offs | `oracle` operates on the private numerical design with rational arithmetic and exhaustive option comparisons. | Both readers share a prose parser, integer-threshold solver and tie resolver. The candidate evaluates both interpretations of a missing accuracy-loss unit. |
| 18 versions | `oracle` consumes typed generation records and the family, bounds and dates. | The predictors share a selection engine. The oracle independently filters and ranks typed versions, sharing the version-label formatter used to construct the public release labels. |
| 19 nested facets | `oracle` scans the actual child rows with the intended facets and quantifier. | Both readers use a compiled alias dictionary built from the same domain vocabulary the writer uses. This is vocabulary sharing, not access to the selected facets. The candidate assumes the benchmark's same-child convention for an unqualified search. |
| 20 revision diffs | `reference` receives the private comparison scope and scans the public snapshots. | Both readers share the dictionary/counter/position diff implementation. The oracle uses independent repeated scans, and both paths implement the same normalized edit representation. |

## Hand decisions and label sensitivity

Seed numbers below refer to `trial(seed)` in the named frozen lane. “Both” refers to the comparator and the candidate.

### 15 CSV

- **Seed 17.** The source header is `Parcel ID, Run, Office, Review, Free text`. Reversing the contiguous run from Parcel ID through Office should deliver `Office, Run, Parcel ID, Review, Free text`. Both policies deliver only `Parcel ID, Office`, dropping Run and the two untouched columns. This is a concrete content loss in the measured distribution. The four original data rows make the same omission visible.
- **Seed 269.** The two clauses ask to omit Status and to tidy missing-looking labels in Status. No transformation of Status can affect an exported cell. The candidate and reference export Memo, Depot, Batch and Member ID. For example, the first row reads `NULL, San José, 056, 00059`. The comparator asks which missing-value rule to use. The public importer default explicitly says to ask for “any requested but unspecified ... missing-value convention.” A literal reading supports the comparator. The lane README settles the scope in favor of observable output, but the public case does not state that exception. The table itself is determined even though the obligation to ask is debatable.

The headline counts artifact equality after reparsing, so they do not assess a user's preference for a particular byte representation. Layout and value instructions also occupy separate, predictable lines, and fields are always backtick-quoted. These engineering choices are appropriate for a bounded importer test.

### 16 historical decisions

- **Seed 6.** Service was March 31 and the register cutoff was April 12. V651, issued March 22 and effective March 17, permits three renewals. The April 23 revision cannot affect what the desk could quote by April 12. The candidate/reference retrieve V651. The comparator retrieves the older V523, “no renewals.”
- **Seed 15.** For September 21 service viewed from September 26, notice N446 has version V501 (one guest, effective September 2, recorded September 10) and V369 (three guests, effective October 4, recorded September 15). The lane treats the later recording as immediately replacing the entire old version. That leaves V387, two guests, in force on September 21. Both readers and the reference return that answer. An office that keeps the earlier version in effect until the later effective date would instead retrieve V501, one guest. The public case gives dates, notice IDs and version IDs, but no transition rule distinguishing those conventions.
- **Seed 16.** “Looking back to 2018-02-16” leaves open whether the date is service time, the knowledge cutoff or both. Both readers and the reference ask for the date roles. If a desk convention takes a single as-of date to mean both, V403, one renewal, is available. The generated label consistently selects one clarification policy. Its correctness depends on what the desk promises users.

These are small one-authority registers. The speed numbers concern in-process filtering, without database access, snapshot materialization, durable indexes or event ingestion.

### 17 deployment trade-offs

- **Seed 7.** A loss of one percentage point from 78.17% permits 77.17%. The p95 ceiling is 126 + 18 = 144 ms. Cedar just meets the accuracy floor and matches spruce at 79 ms. Both qualify and tie for fastest, so both readers correctly ask the user to choose between cedar and spruce.
- **Seed 10.** From 73.33%, an unspecified maximum loss of eight could give a 65.33% absolute floor or a 67.4636% relative floor. The 7% latency allowance gives 143.38 ms. Larch, at 73.33%, 108 ms and 38 cents, is cheapest under both interpretations. The candidate/reference select larch. The comparator asks for the accuracy-loss unit. The uncertainty is real but has no bearing on this decision.

**Formatting transfer witness.** Take a current measurement of `80.00%` and 100 ms, allow a drop of at most five percentage points with no hard latency ceiling, and request the fastest passing replacement. Use A at `70.00%`, 10 ms, two cents and B at `80.00%`, 40 ms, three cents. Both readers select B. Change only the spelling of the current accuracy to `80%`. Both now select A, which loses ten percentage points. The shared `bp` parser strips punctuation and treats the resulting integer as hundredths of a percent. Generated tables always display two decimal places, so the perfect development candidate result measures one precision convention. This witness is outside the generated distribution.

### 18 versions

- **Seed 5.** “An upload on 2030-05-20 already missed the boat” excludes May 20. The latest eligible stable upload before then was 5.13.10 on May 5. The May 13 stable upload requires runtime 16, while the current runtime is 15. The comparator selects the much older 6.0.0. The candidate asks whether the deadline is inclusive. The reference's exclusion is supported by the wording.
- **Seed 48.** Stable 6.7.0 and 6.7.2 both require runtime 17 and the current runtime is 16. The half-open interval excludes 6.8.0. Both 6.7.1-rc.2 and 6.7.1-rc.10 qualify after the stable fallback. Candidate/reference select rc.10, whose serial is numerically larger. The comparator selects 7.0.0 outside the requested interval.

**Composition transfer witness.** On the unmodified seed 5 catalog, replace the request with “Choose the highest eligible stable version published before 2030-05-20.” The release date now limits eligibility, while the version number determines the maximum. The correct selection is 6.0.0, published March 21. Both readers select 5.13.10 because the presence of a date filter also switches their shared ranker to publication-date order. The generated families keep these two requirements coupled. This ambiguity is resolved by the changed request; the discrepancy is a software limitation outside the generated families.

### 19 nested facets

- **Seed 1.** “Return itineraries with bike storage, quiet carriage and wifi.” R22 has all three on one leg. R13 and R72 also provide all three across the itinerary. The candidate/reference return R22. The comparator returns R13, R22 and R72. The public case contains only domain, request and records. It never states the same-leg default. Both answers therefore have a defensible reading for an independent recipient of this input.
- **Seed 8.** The requester expressly allows piecing the list together from whichever legs offer the amenities. R41 has both on one leg and R74 has them across two. The comparator/reference return both. The candidate drops R74. This is a concrete regression under a determinate request.
- The default can reverse the headline on the reported **development** block. Every one of its 200 unqualified cases has a forced split-only witness. With the authored convention, the candidate beats the comparator 1,600 to 1,299 of 1,800. Excluding those 200 gives 1,400 to 1,299 of 1,600, a 6.31 percentage-point difference. Applying an itinerary/hotel/course-wide default only to those same 200 instead gives 1,400 to 1,499 of 1,800, a 5.50-point candidate deficit. This is a sensitivity calculation, not a reclassification of the official campaign. The benchmark's balanced family proportions and its unstated interface convention both matter.

The query-rate comparison includes temporary posting-list construction on small in-memory catalogs. It does not measure a persistent search index. The shared reader already recognizes the exact generated amenity names and their predefined aliases.

### 20 revision diffs

- **Seed 9.** A copy of Fallow is inserted but the requester asks about fixed numbered slots. The observable changes are slot 3 Cold morning → Fallow, slot 4 Fallow → Cold morning, slot 7 Juniper → Fallow and slot 8 empty → Juniper. Candidate/reference produce these four edits. The comparator reports only a +1 Fallow quantity change.
- **Seed 31.** The user asks to track permanent identifiers. Only R768 changes, from Hub to Kit. Both readers and the reference return this one row edit even though Hub appears on several other rows.
- **Seeds 5 and 14.** At seed 5 the keyed snapshots are identical. At seed 14 the generator exchanges an ID but the published format is a plain list, so the visible snapshots again match exactly. Every admissible comparison returns an empty diff on those examples. Under the generation distribution, unchanged snapshots (1/8) and plain-list ID exchanges (1/16) together account for an expected 18.75% of all trials on which no admissible intent can be distinguished by the output alone. Other edits can also agree across scopes. The headline validly measures delivered changes, but a success on these cases provides no evidence of scope recognition.

## Local CPU spot timings

All numbers are median microseconds of process CPU per case over seven passes on seeds 0–47, on the shared campaign host. I materialized the public cases first, then alternated the order of the baseline/candidate/full-trial batches. Lane 15 predictor times include parsing the exported file through the importer. Full trial includes creating a new case, constructing the reference and executing both policies. It excludes outer campaign JSON encoding, metrics and checkpointing. Short batches, interpreter caches, case mix and host load make this a scale check only.

| Lane | Comparator | Candidate | Full trial |
| --- | ---: | ---: | ---: |
| 15 CSV | 47.6 | 56.5 | 227.1 |
| 16 historical decisions | 43.2 | 36.3 | 197.1 |
| 17 deployment trade-offs | 11.7 | 16.8 | 125.4 |
| 18 versions | 40.4 | 56.5 | 263.1 |
| 19 nested facets | 35.2 | 44.1 | 193.7 |
| 20 revision diffs | 15.1 | 18.7 | 107.1 |

## Reproduction

Run this from the frozen experiment root. The command disables bytecode writes and prints the 15 referenced original cases. The additional changed inputs above are explicitly identified as transfer probes.

```python
from pathlib import Path
import runpy

seeds = {
    "15_csv": [17, 269],
    "16_asof": [6, 15, 16],
    "17_tradeoff": [7, 10],
    "18_versions": [5, 48],
    "19_facets": [1, 8],
    "20_changes": [9, 31, 5, 14],
}
for lane, sample in seeds.items():
    module = runpy.run_path(str(Path("lanes") / lane / "experiment.py"))
    for seed in sample:
        print(lane, seed, module["trial"](seed))
```

Invoke the snippet with `python -B`. For the precision witness, use the generated phrasing “Allow an accuracy drop of at most 5 percentage points from the current release. Latency has no hard ceiling. Select the fastest passing replacement.” The two candidates use the same field names as the seed 7 records. For the composition witness, run either predictor directly on the seed 5 public case after changing only its request string as quoted.
