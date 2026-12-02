# Twenty experiments on carrying out a user's intent

This campaign tests whether a change in interpretation leads to the requested action or artifact under varied wording, state and competing choices. Each experiment has its own author, transparent baseline, candidate policy, case generator and exact outcome. The same public input goes to both policies. The [experiment roster](EXPERIMENTS.md) links every lane to its author, comparisons and limits. A generated seed is a trial, and repeated wording or equivalent decisions can occur across seeds.

## Timing protocol and hard stop

The user set a hard stop of **4:00 p.m. Central on December 1, 2026** after the registered run started at **1:34:23 p.m.** on that day. The live workers close their batches early enough to archive and publish the measured evidence by the cutoff. The table will report the measured duration. The original three-hour target exceeds the time available. [Timestamped launch evidence](https://github.com/scking21/rumbo/pull/84#issuecomment-7323049905)

Twenty independent Python processes run on one shared host. Each worker repeatedly generates a new case and executes both policies. The supervisor requires at least 10,800 seconds of overlapping execution and 10,800 credited seconds for every lane in a single uninterrupted campaign attempt. Setup, sleep, breaks between attempts and time spent waiting for GitHub do not count. Process CPU time is reported separately from wall time on the shared machine. A checkpoint records start and end, CPU time, first seed, number of matched predictions, error categories, public-input diversity estimate and result digest. Checkpoint chains permit independent verification. Failed or interrupted attempts remain visible.

The three hours refer to the continuously executing experiments. The twenty research agents design and validate those experiments in waves under the session concurrency limit. Each lane uses deterministic policies unless its report explicitly states a measured model condition.

## Reproduction

From the repository root, run the supervisor with a new or previously interrupted evidence directory. A full run requires a Linux host, Python 3.11 or later and three hours of concurrent execution.

```sh
python3 -B experiments/intent-twenty/campaign.py run /tmp/rumbo-twenty-evidence
python3 -B experiments/intent-twenty/audit.py /tmp/rumbo-twenty-evidence/attempt-001 --replay
```

The registered run uses 25-second batches, an observation at least every eight trials, and a 12-second ceiling on any observed step or checkpoint gap. Each process starts from the same monotonic gate. Trials and verification digests use a fixed Python hash seed. A worker error or a discontinuity invalidates the attempt for the three-hour result. Earlier attempts retain their own evidence and seed ranges.

The run closed ahead of the four p.m. hard stop after 8,410.201 seconds of common execution. All twenty lanes recorded 116,705,776 paired trials. [Verified results, per-lane counts, timestamps and replay](results/README.md) Research code and data are confined to this directory.

## Independently worded inputs

A separate transfer check samples eight public inputs in each of six language-facing lanes, covering distinct case families first. Six other agents rewrite only the user wording while preserving the same task. They receive neither the comparison code nor the predictions. A separate reader checks equivalence before the comparison is scored. The pre-scoring design SHA-256 is `480d1c1a8aed84427f9825d681ea4e09af51aa8ea3dd8c0dba47c6e2939a2806`. The candidates went from 42/45 exact decisions to 15/45 on rewrites rated equivalent. Six masked native readers recovered 45/45 in a separate follow-up. [Independent wording, failures and reader submissions](transfer/README.md)

## Interpreting the scored answers

Independent reviewers found cases where the expected action depends on an unstated convention. For example, an itinerary search can require two amenities on one leg or permit them on different legs. That choice alone reverses which method leads on a development comparison. The published scores retain the original key, and the audit documents alternative readings. [Twenty-lane reference and timing audit](quality/README.md)

## What happened on fresh requests

On 22 independently written ranking requests, a revised reader produced the intended result 17 times. Both original readers raised an exception on all 22. In a separate calendar experiment the revised and original scoped readers each solved 5 of 24 requests, while a simpler reader solved 9. Preserving a moved appointment fixed the known development example. New ways of specifying the start date kept the repair from reaching that decision on the held-out pairs. [Ranking results and errors](transfer/topk-followup/README.md) · [Calendar results and missed cases](transfer/recurrence-followup/scored/REPORT.md)

On 1,350 fresh catalogs the itinerary candidate led by 16.22 percentage points when unqualified amenities had to occur together. When the same wording allowed amenities anywhere in the itinerary, the candidate trailed by 4.37 points. Accepting either answer on ambiguous requests gave the candidate a 5.93-point lead. [Independent interpretation sensitivity and intervals](quality/facet-sensitivity/README.md)

## Performance with setup and updates included

On two workloads starting with 4,096 events, a retained index used 678× and 2,144× less CPU time per warm lookup. Constructing and updating the index reduced its advantage across 64 reads to 7.35× and 6.69×. For one read, scanning used 17% and 15% of the index method’s CPU time. The two implementations agreed on all 3,240 oracle checks across 18 new histories. [Paired CPU and wall timings, workload definitions and limits](quality/lookup-replication/README.md)

The research notes connect experiments on clarification, intent summaries, agent evaluation and benchmark validity to specific follow-up tests for Rumbo. [Primary studies from OpenAI, Anthropic and Google](quality/research/README.md)

Four fresh model readers then received the public cases and format instructions. They produced the exact action on 22/22 ranking requests and the correct dates or clarification on 24/24 calendar requests. All 46 assignments counted, with coverage and individual answers archived. There was one model response per case. The experiment measures these curated English requests and does not establish how the readers would perform in production. [Masked packets, returns, exact scoring and limitations](transfer/native-followup/README.md)

## Locale transfer and the production handoff

Six isolated readers chose one of eight registered actions for 24 equivalent requests in English, Spanish and German. Each language scored 23/24 against Amazon MASSIVE. The same time-zone conversion was classified as a time query in all three. Training lexical classifiers in the target language raised Spanish from 13/24 to 19/24 and German from 6/24 to 18/24. The data are public, and prior model exposure is possible. [Original requests, reader responses, classifiers and source provenance](transfer/multilingual/README.md)

A smoke test exercised the published Claude hook and Codex handoff helper on a synthetic crowded decision record. Both retained the two decision IDs at a budget of 1,500 Python characters, while omitting both full source quotes. Both quotes were still recoverable by ID. [Pinned production code paths and repeatable handoff smoke](quality/production-handoff/README.md)

## Handoff summaries and changed instructions

Four encoders summarized twelve short evolving requests, and independent successors had to recover the updated action, standing constraint and unresolved decision without the original turns. Both ordinary prose and a fielded handoff under the same 45-word budget preserved all 36 answers. This packet reached a ceiling and gives no basis for preferring either format. [Masked assignments, actual handoffs, downstream decisions and replay](transfer/summary-preservation/README.md)

A harder eight-conversation test hid four downstream questions per case from the handoff writers. Under a 35-word limit, successors recovered 30/32 answers. With 85 words they recovered 32/32. The longer summaries gained two answers and lost none. One gain depends on a strict distinction about placement inside a folder. An independent source review found the open issue explicitly retained in 5/8 short summaries and 8/8 longer ones. [Cases, exact gains, sensitivity and limitations](transfer/summary-capacity/REPORT.md)

A follow-up gave six independent readers real crowded handoff output from the two pinned adapters. Replacing an equal-length omission marker with a cue to look up the exact item produced 12/12 correct target decisions in both arms. Each arm completed all twelve independent postings and made eighteen lookups. The shared instructions had already explained how to look up an item. [Complete exposed surfaces, tool events and replay](transfer/handoff-lookup/README.md)

A separate fixture author supplied twelve new workflows. On their original records the candidate changed none of the 24 rendered views, and both arms tied on every primary and independent task. A subsequent stress test added the same sixteen items to each record. Both arms still got every primary decision right. On Claude, the candidate raised complete workflows from 10/12 to 12/12. Codex stayed at 12/12. Lookups fell in both adapters. Both extra wins came on cases where the candidate highlighted the wrong quote and exposed the relevant item IDs. [Pressure study, costs, individual losses and limits](transfer/quote-placement/REPORT.md)

[Independent model sessions and their first submissions](quality/SESSION-EVIDENCE.md)

[Additional hour of research on recovering missing instructions](extension/README.md)

[Additional 30-minute study of assumed instructions, handoff wording and summary errors](continuation/README.md)
