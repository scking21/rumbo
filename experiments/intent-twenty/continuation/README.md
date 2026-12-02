# When does a remark authorize the next action?

This separate 30-minute round began December 1, 2026 at 5:40 p.m. Central. Its deadline is 6:10 p.m. Central. The prior campaign ended with its own timing receipts. [Previous report](../extension/README.md)

The previous rule reduced unsupported routing from seven cases to three while raising unnecessary questions from two to seven. This round tests whether preserving who approved what, the applicable scope and an outstanding condition helps without suppressing valid instructions. It also tests whether a correct interpretation survives compression into a handoff. [Starting counterexample](../extension/speech-act/README.md)

The research plan includes a matched, blinded native-reader comparison, a two-stage handoff comparison with the action menu withheld from summarizers, a sustained deterministic state-transition test, and a real helper study of parameter mismatches. An external analysis will test summary checking against human factual-error annotations. Case authors, prompt conditions, generator seeds and first outputs are recorded separately. Results will appear here as their replays finish.

## First reader results

| Task | Outcome |
|---|---|
| Choose the authorized action from the original history | Both prompts scored 32/32. Every paired edit changed the final user turn. [Full-history results](native/RESULTS.md) |
| Choose from the successor's handoff | Both formats scored 32/32. Readers who saw only the action menu scored 10/32 by always asking. One handoff nevertheless assigned the user's own transcription task to the successor. [Handoffs and exact decisions](handoff/REPORT.md) |
| Detect factual errors in published dialogue summaries | Full review scored 29/32, two retrieved turns scored 28/32, and reopening nine conversations scored 29/32. Review fixed two false alarms and introduced one new miss. [Human labels and paired evidence](dialogue-audit/README.md) |

The studies test different units. Choosing an option can receive full credit when the surrounding handoff makes up an extra job. In a separate DiaSumFact conversation, a two-turn reader caught a summary that turned a tentative prediction into a preference. A second reader accepted that summary after seeing the entire conversation.

## Research informing the design

OpenAI's summarization evaluation separates alignment to the source from coverage of relevant information. We separate the successor's chosen action from what the handoff says about other work. [OpenAI Cookbook](https://developers.openai.com/cookbook/examples/evaluation/how_to_eval_abstractive_summarization)

Anthropic describes retaining unresolved issues during context compaction. We test that concern by withholding the successor's action menu when the handoff writer summarizes several open jobs under one word limit. [Anthropic, Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)

Google's TRUE evaluation compares factual consistency judgments against human annotations at the individual-example level. We report paired judgments and the specific errors that change when a reader gets more context. The external labels come from Zhu and colleagues' DiaSumFact dataset. [Google Research, TRUE](https://research.google/pubs/true-re-evaluating-factual-consistency-evaluation/) · [DiaSumFact](https://aclanthology.org/2023.acl-long.377/)

## Looking up the wrong parameter

On 40 independently authored queries, a check for the requested parameter cut unsupported direct reports from 10 to 2. It also sent nine previously correct direct answers to review. Joint accuracy moved from 21/40 to 20/40. A source-aware reader matched all 40 semantic keys, including eight cases where the expected quote was a sentence inside a longer human turn. Requiring a whole-turn match reduced its score to 32/40. Both shipped lookup entry points produced identical packets across the research variants. [Lookup comparison and full replay](parameter/README.md)

On the separate 32 editing cases, reopening the source whenever a handoff reader wanted to ask consulted ten original conversations. All ten questions were already warranted. Reopening changed no decisions. This simulation uses first responses from separate readers. [Reread costs and per-case decisions](reopen/RESULTS.md)

A separate cost calculation makes the assumption explicit. If the only two penalties are an unsupported report and an unnecessary review, the revised helper breaks even when an unsupported report costs 9/8 as much as an unnecessary review. On the same 40 cases, the best-performing routing method changes with the price of rereading and with the definition of an adequate quote. [Reproducible cost comparison](lookup-cost/README.md)

## What carried over to fresh inputs

* **Parameter lookup.** A narrower rule withholds the answer only when it recognizes a concrete parameter conflict. On a subsequent independently authored set it improved from 16/28 to 21/28, preserving all 13 valid direct answers. Unsupported reports fell from 12 to 7. For example, it still accepted an audio sampling rate in response to a question about encoded bit rate. [Prospective study and research patch](parameter/prospective/README.md)
* **Checking summaries against human labels.** On 27 other dialogues, asking readers to check who acted, how certain a claim was, the event type and its current status improved agreement from 24/27 to 26/27. One missed error and one false flag were corrected, and the prompts shared another missed error. Only two cases changed. The 27 dialogues previously served as lexical calibration data for the first study. This prompt comparison used fresh model judgments and the full conversations. [Blinded external transfer](modal/RESULTS.md)
* **Rewritten editing instructions.** A judge accepted 11 of 24 independently reworded cases as equivalent and marked the other 13 uncertain. On those eleven, the temporal parser fell from 10 correct to 1. It returned KEEP on every rewrite, missing nine authorized edits and one need for clarification. [Original and rewritten instructions, with disputed pairs](stress-wording/REPORT.md)

## What the action menu missed

Two independent blinded reviewers checked each of the 64 handoffs for added or lost intent. Both flagged the same invented transcription task in an ordinary handoff. They agreed on 63/64 verdicts, with one disagreement about timing. The reviewers knew only the handoff and source. The coordinator had seen the example when this exploratory audit was designed. [Open-ended audit and all 128 judgments](open-audit/REPORT.md)

Two other reviewers inspected the actual clarification questions on all ten cases where both prompts had correctly asked. Both flagged one question from each prompt for pressing the user to make a decision. One ordinary question demanded a choice today for work deferred until tomorrow. One evidence-prompt question asked the user to pick a design treatment while they were collecting opinions. The reviewers agreed on 12/20 three-way judgments. [Question wording, individual reasons and limits](question-audit/README.md)

On the eleven equivalent rewrites, two blinded model readers given the operating rules recovered **11/11** decisions. For a given case, different readers saw the original and the rewrite. This comparison isolates a failure of the frozen parser on clear examples. Both readers had explicit definitions of status events, scopes and revisions. [Full-history reader control](stress-native/REPORT.md)

The lookup study's source-aware reader matched 28/28 on the new whole-turn cases, with valid original citations for all 13 direct answers. The narrow veto consulted the full reader on only five queries in a routing simulation. The same seven wrong direct reports passed through without review. [Full source and conditional routing](parameter/prospective/semantic-extra/REPORT.md)
