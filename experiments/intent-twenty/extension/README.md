# Recovering user intent from an incomplete handoff

When the missing information was available, keeping the actual conversation made the largest difference. Six readers applied free-form edits to SQLite records. Both full-conversation prompts produced the exact requested state on 16/16 cases. Readers given only the latest reply succeeded on 2/16. On a separate benchmark using crowd-authored search replies, retaining the answer to a clarification raised forced recovery of the assigned intent from 5/32 to 20/32. [SQLite state and first commits](open-parameters/RESULTS.md) · [Qulac results and original paper](public-clarifications/README.md)

## What changed when the evidence changed?

| Comparison | Observed outcome |
| --- | --- |
| Search with and without the requester's reply | Ten of 16 Qulac topics improved and six tied. A fresh panel reproduced the same 5/32 and 20/32 after the options were reversed. Readers abstained on ambiguous cases even when the experiment also required recording a guess. [Matched topics, replies and abstentions](public-clarifications/README.md) |
| Ordinary handoff vs. explicit instructions to consult evidence | Both prompts scored 24/24. The evidence-aware readers made 26 local record reads and the ordinary readers made 32. They opened the decisive source first on 8/8 vs. 3/8 recoverable cases. [Intervention, strong ordinary control and logs](native-readers/RESULT.md) |
| Two different answers to the same clarification | Four readers completed both requested operations on 32/32 versioned handoffs. They acted on all 16 resolving replies and asked on all 16 uninformative or missing replies. The task supplied the question and answer options. [Frozen replies and first decisions](clarification-turn/README.md) |
| Scoped source lookup in the actual Rumbo helpers | Both the revised command and a persistent reader using stock commands scored 20/24. The revision used 24 helper invocations per integration and stock used 107. Both paths still accepted a weekday for a time-of-day request. The original and revised research patches are included. [Claude-side and packaged Codex receipts](product-recovery/README.md) |
| Read the exact proposal the owner cited | On 22 independently authored cases the most-recent-proposal rule scored 18, unrestricted ID lookup scored 15, and scoped ID lookup scored 20. The scoped reader missed a natural-language acceptance and a cancellation. [Policy, exact inputs and error traces](citation-repair/README.md) |
| Require evidence that a queue mention actually gives an instruction | A stricter rule fixed the original past-shipment error. Across 24 new cases, unsupported actions fell from seven to three and unnecessary questions rose from two to seven. Exact accuracy fell from 15/24 to 14/24. [Matched cases, costs and regressions](speech-act/README.md) |

Across the five native-reader comparisons, 28 fresh reader sessions returned 280 scored first records. These include paired conditions, counterfactual replies and the repeated Qulac panel. The independent units are the cases or topics listed above. [Session and record counts by study](native-panel-totals.json)

The independent reviewer found that all 24 secondary answers in the first handoff study already appeared verbatim in their handoffs. Repeating the displayed question would have passed its lexical test on all eight unresolved cases. The source logs establish local reads. Several can occur within one model tool turn. These details limit claims about independently generating a clarification or saving user time. [Independent methods audit and executable checks](independent-audit/AUDIT.md)

One failure involved the owner's statement that Indigo handled a previous shipment. The rule treated this as permission to route the current draft to Indigo. A follow-up gate caught this example, then missed ordinary language authorizing a current choice. Two blinded native readers interpreted the 24 follow-up cases correctly. The simple gate and an imperative-only control made identical decisions. [Role-change counterexample](independent-audit/AUDIT.md) · [Complete follow-up scores](speech-act/README.md)

The pinned base revision and the proposed helper patch each passed the same finite 216-test core selection. The full strict runs timed out at 248 visible completions each. Both partial adapter runs recorded the same two timing failures under shared host load. [Commands, individual failures, wall limits and paired regression logs](product-broad-check/README.md)

## Timing and proof

The user authorized an extra work hour from **4 to 5 p.m. Central on December 1, 2026**. Twenty deterministic workers opened their common gate at **4:01:42.982 p.m.**, each with a fresh seed range. The registered target was 3,325 seconds of common first-to-last span and credited batch time on every worker. The earlier campaign has its own ledger. [Extension registration](registration.json) · [Earlier results](../results/README.md)

At the 4:28 p.m. checkpoint the verifier had checked 3,915 batches and 17,452,552 paired trials and independently replayed 87,896 trials. The figure traces every worker and shows gaps. A separate four-policy attribution experiment also committed its block hashes as it ran. Generated trial counts measure executions of fixed generators. The primary native panels, independent source authoring and timings are recorded in the individual studies. [4:28 chart and chain tips](timing-figure/README.md) · [GitHub's timestamp](https://github.com/scking21/rumbo/pull/84#issuecomment-7327917706) · [Source-attribution half-hour anchor](source-attribution/evidence/half-hour-anchor.json) · [Four-policy protocol and hand fixtures](source-attribution/README.md)

## Research behind the comparisons

Google's *Learning to Clarify* studies choosing a dialogue action and using a user's next response. OpenAI's GDPval reports lower performance under reduced context and discusses what single-turn evaluations miss. Anthropic's *Trustworthy agents in practice* distinguishes information an agent can recover itself from decisions that require asking the user. These motivated the follow-up, context and source-lookup comparisons above. The measured results are specific to these packets. [Google Research](https://research.google/pubs/learning-to-clarify-multi-turn-conversations-with-action-based-contrastive-self-training/) · [OpenAI](https://openai.com/index/gdpval/) · [Anthropic](https://www.anthropic.com/research/trustworthy-agents)

At 4:48 p.m. the thirty-three million paired trials already committed were anchored to all twenty ledger chains. GitHub's subsequently assigned comment ID selected twenty more batches containing 89,144 trials. All regenerated digests matched. [Independent replay selection and results](checkpoint-challenge/README.md) · [4:48 GitHub timestamp](https://github.com/scking21/rumbo/pull/84#issuecomment-7328365171)

[Completed source-attribution comparison, full block ledger and replay](source-attribution/RESULTS.md)

## Timed replication result

The twenty frozen experiments recorded **41,090,256 paired trials in 8,337 batches** on the new seed ranges. Their common execution interval was **3,348.110 seconds**, with at least **3,334.079 credited seconds per worker**. The earlier campaign has its own ledger and observation window. [Extension timing, raw compressed ledgers and independent replays](timed/README.md)

The common first-to-last span includes checkpoint gaps. After accounting for missing credit across every worker, at least 3,121.693 wall seconds had credited batches on all twenty. The workers used 3.187 total process CPU hours. [Timing calculation](timing-figure/activity.metrics.json)

![Verified deterministic work and checkpoint gaps for twenty lanes](timing-figure/activity.png)

The sign of the accuracy change matched between the two seed ranges on 20/20 experiments. [Paired changes and the weakest case family in every experiment](replication-comparison/RESULTS.md)
