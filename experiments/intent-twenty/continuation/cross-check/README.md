# Independent tabulation of published results

On the prospective lookup challenge, the narrow veto gained five cases and lost none against the previous helper. All seven remaining failures produced direct reports, so reopening its five reviews recovered none. On the eleven editing rewrites a judge accepted as equivalent, the temporal parser lost nine previously correct decisions and gained none. The two outcomes measure different tasks. [Verified counts](results.json)

The calculation reads the published first judgments, case allocations, author keys, emitted lookup packets, reader predictions and archived rewrite decisions. It derives the human reference labels directly from the pinned DiaSumFact annotations. It compares the recomputed values with the studies’ published counts and case-level exceptions using an independent implementation. [Tabulation program](check.py)

| Evidence | Comparisons reproduced |
|---|---|
| Handoff and clarification audits | Agreement across 64 handoffs, all disputed or flagged handoffs, the two reviewers’ agreement and pressure flags for the 20 questions |
| DiaSumFact | Verdicts for two-turn, full and selective reading on 32 dialogues, the nine simulated reopenings, and paired effects of precision prompting on 27 disjoint dialogues |
| Lookup | Exact actions, evidence IDs, history IDs and recorded quotations from the emitted CLI packets, equality between the two entry points for each case and policy, whole-turn citation checks for direct reports, and substitution of a full-reader judgment on review |
| Rewritten editing instructions | The semantic judge’s decisions for 24 rewrites and changes in correctness on the accepted subset, using the archived parser predictions |

One full reader judgment per case supplies every simulated lookup policy that requests review. The 40- and 28-case lookup sets each had one independent author. The two dialogue panels use one reader per case and condition. The second panel’s 27 dialogues had already supplied calibration data for the first study’s lexical baseline. The handoff and clarification audits were designed after candidate defects were known. One judge ruled 13 of 24 editing rewrites uncertain, including nine with “Signal” in the source.

This check reuses the original study outputs. The individual study replays cover collection integrity, execution of the product, regeneration of parser predictions and reconstruction of reader packets. All 54 archived modal responses had valid JSON and recognized IDs. A separate review of the modal scorer identified a protocol issue in handling malformed new submissions. That issue leaves the recorded tally at 24/27 and 26/27. [Modal protocol](../modal/PROTOCOL.md) · [Modal scorer](../modal/replay.py)

## Reproduce the tabulation

From this directory, fetch the pinned public annotation file to a writable location. The helper and the tabulation both check its SHA-256. The tabulation takes the upstream file as its sole required argument and locates the continuation tree relative to this directory. For a separate copy of the studies, add the option `--root PATH`.

```sh
python3 ../modal/fetch_source.py annotations.json
python3 -B check.py annotations.json > reproduced.json
cmp reproduced.json results.json
sha256sum -c MANIFEST.sha256
```
