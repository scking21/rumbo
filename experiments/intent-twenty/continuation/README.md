# When does a remark authorize an action?

The strongest lookup result came from withholding an answer when the evidence contained a recognizable conflict with the parameter the user asked about. On 28 newly authored questions, this change raised exact matches from **16 to 21**, retained all **13 valid direct answers**, and reduced unsupported reports from **12 to 7**. A separate source-aware reader supplied the correct disposition and exact supporting citations on **28/28**. The patch, both original CLI entry points, all misses and the independent replay are archived here. [Prospective lookup study](parameter/prospective/README.md) · [Source-aware reader](parameter/prospective/semantic-extra/REPORT.md)

The study also found a failure hidden by perfect action scores. An ordinary handoff told the successor to record comments the user said they were transcribing themselves. The successor still chose the correct menu option. Two independent reviewers flagged the added task. On separate tasks, reviewers also found questions that pushed the user to make a decision they had deferred. [Handoff audit](open-audit/REPORT.md) · [Clarification wording](question-audit/README.md)

## What changed under independent tests

| Test | Comparison and result |
|---|---|
| Direct reading of 32 matched editing tasks | Both prompts scored **32/32**, including ten warranted questions. All 16 matched pairs changed the final user turn, and a rule that always cites that turn gets perfect citation coverage. [First responses and citations](native/RESULTS.md) |
| Passing four jobs through a 75-word handoff | Both handoff formats preserved all **32/32** menu choices. Without a handoff, readers asked on all 32 and scored **10/32**. Two reviewers each checked all 64 handoffs and agreed on 63 verdicts, including the invented transcription task. [Encoding and decoding](handoff/REPORT.md) · [128 open judgments](open-audit/REPORT.md) |
| Evaluating the clarification itself | Both reviewers flagged one question per prompt. The ordinary question pressed for a choice today on work deferred until tomorrow. The other prompt asked the user to choose a design treatment while they were gathering opinions. The reviewers agreed on **12/20** assessments of question wording. [Questions, reasons and agreement](question-audit/README.md) |
| Reopening an editing conversation | Reopening whenever the reader selected ASK consulted **10/32** full histories and changed zero decisions. Triggering on disagreement between handoffs reopened none. [Case-by-case replay and reread cost](reopen/RESULTS.md) |
| Detecting factual errors against human labels | Two retrieved turns scored **28/32**, full reading **29/32**. Reopening the nine conversations whose reader asked for more context fixed two false alarms and introduced one missed error. A full reader approved a sentence that converted a tentative prediction into a preference. [Errors, costs and human labels](dialogue-audit/README.md) |
| Checking who acted, certainty, event type and status | On the other **27** dialogues, ordinary full readers scored **24/27**, and readers given the precision prompt scored **26/27**, with two gains and zero losses. These dialogues had supplied the first study's lexical calibration. The second comparison used fresh judgments and full conversations. [Blinded follow-up](modal/RESULTS.md) |
| Broadly withholding lookup answers | On the first **40** independently authored queries, a parameter check reduced unsupported reports from **10 to 2**, while losing nine previously correct direct answers. Exact matches fell from **21 to 20**. Eight expected quotations were excerpts within longer user turns. [Both actual lookup entry points](parameter/README.md) |
| Withholding only on a recognizable parameter conflict | The later **28-case** challenge required whole-turn quotes. The narrower rule gained five exact decisions over the previous helper and lost none. Remaining wrong direct answers included using a pickup date as a delivery date or a sampling rate as an encoded bit rate. All four product variants used both source and packaged CLIs. [Prospective cases and patch](parameter/prospective/README.md) |
| Interpreting rewritten editing instructions | A judge accepted **11/24** original and rewritten instructions as equivalent and marked 13 uncertain. The frozen candidate fell from **10/11 to 1/11** on the accepted pairs. It selected KEEP on every rewrite, missing nine edits and one clarification. Model readers given the operating rules scored **11/11** on both wordings. [Transfer, including all disputed pairs](stress-wording/REPORT.md) · [Independent model readers](stress-native/REPORT.md) |

A higher cost for acting on an unsupported answer can change which lookup policy is preferable. On the first 40 cases, preventing eight unsupported reports cost nine extra unnecessary reviews. The trade breaks even when an unsupported report costs 9/8 as much as an unnecessary review, if these are the only two penalties. Pricing a full reread or requiring exact whole-turn attribution changes the outcome again. [Seven simulated routing policies and cost thresholds](lookup-cost/README.md)

## Proof of work

This separate 30-minute work window ran from **5:40:25 to 6:10:25 p.m. Central on December 1, 2026**. It includes study design, collection of model judgments, local runs, replay and publication. The earlier hour has its own receipts. [Starting registration](registration.json) · [Earlier hour](../extension/README.md)

* The deterministic worker recorded **21,615,360 paired cases in 5,629 complete batches** across 24 scripted families and seven fixed policies. The first-to-last batch span was **1,383.465 seconds**. Sum of time executing complete batches was **1,018.400 seconds**, including **939.526 seconds** of process CPU. Time between batches received no credit. [Timing and all outcomes](temporal-state/REPORT.md) · [Full original ledger](temporal-state/batches.jsonl)
* On that generated distribution, candidate accuracy was **97.22%** and the existing contextual comparator achieved **76.39%**. Cases share templates, a trusted scope tag and a small vocabulary. The natural-wording test in the table shows how sharply those results change outside the generator. [Generator, policy comparisons and family-level errors](temporal-state/REPORT.md)
* At 5:55 p.m., a GitHub-timestamped checkpoint recorded **12,840,960 cases**, the measured CPU time and the hash of the last completed batch. Its externally assigned comment ID selected **12** groups for a further **46,080-case** replay covering the beginning, middle and end. [Live checkpoint](https://github.com/scking21/rumbo/pull/84#issuecomment-7329928546) · [Selection rule](STRESS-REPLAY.md) · [Recomputed outcomes](checkpoint-replay/results.json)
* Two additional processes independently reran **21,615,360 of 21,615,360 cases** with the same frozen code, checking each reproduced batch's outcome digest. Replay CPU was excluded from original test credit. [Replay receipts and coverage](full-replay/results.json) · [Replay commands](full-replay/README.md)

These studies measure discrete choices, source faithfulness and repeatability. The generated volume does not increase the number of independently authored requests or measure a production improvement factor. Each model-reader presentation has one first response unless the report explicitly gives duplicate ratings. Several tasks reused model infrastructure. The human factuality labels came from a public benchmark whose presence in model training is unknown.

## Verify this checkout

The frozen factuality scorer stopped on certain malformed hypothetical returns. A corrected input reader implements the registered rule that missing or malformed judgments count wrong. All 54 actual judgments were valid and reproduced byte for byte. [Contract, edge cases and correction](modal/contract/README.md)

Local product checks passed all 533 browser-enabled tests and 206 installed-wheel tests. Of 609 legacy adapter tests, 608 passed and one required root ownership of a temporary directory. The legacy suite completed in two segments. [Counts, source revisions and rerun details](PRODUCT-QA.json)

A separate scorer reconstructed the main handoff, clarification, lookup, dialogue and wording comparisons from first judgments and original CLI packets. The output matched the published counts. [Independent tabulation](cross-check/README.md)

With Python 3.12, download the pinned external annotations once and run the study verifier from this directory. The verifier checks the manifests, sealed first judgments and numeric results, both CLI evidence sets, every archived stress batch and the independently selected replays. The study reports include commands for fresh CLI builds or full outcome regeneration.

```sh
curl -fsSL https://raw.githubusercontent.com/731935354/Dia-Sum-Fact/fdec07df7ed239360c1f7d4b69f67c5289a335d0/annotations.json -o /tmp/rumbo-diasumfact.json
python3 -B verify.py /tmp/rumbo-diasumfact.json
```

## Research behind the experiments

OpenAI's summarization evaluation separates alignment to the source from coverage of relevant information. We scored the successor's chosen action and separately checked the rest of the handoff for invented work. [OpenAI Cookbook](https://developers.openai.com/cookbook/examples/evaluation/how_to_eval_abstractive_summarization)

Anthropic describes retaining unresolved issues during context compaction. Our summarizers had to carry four current jobs through one word budget without seeing which action options their successors would get. [Anthropic, Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)

Google's TRUE evaluation compares factual consistency judgments against human annotations at the individual-example level. We retained paired decisions and reported which source-access changes fixed or introduced an error. Zhu, Qi and Lau supplied the published DiaSumFact annotations. [Google Research, TRUE](https://research.google/pubs/true-re-evaluating-factual-consistency-evaluation/) · [DiaSumFact paper](https://aclanthology.org/2023.acl-long.377/)
