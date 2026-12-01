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

The studies test different units. Choosing an option can receive full credit when the surrounding handoff makes up an extra job. A factuality check can catch the added claim even when it reads only two turns, and a second reader with the entire conversation can still agree with the inaccurate claim.

## Research informing the design

OpenAI's summarization evaluation separates alignment to the source from coverage of relevant information. We separate the successor's chosen action from what the handoff says about other work. [OpenAI Cookbook](https://developers.openai.com/cookbook/examples/evaluation/how_to_eval_abstractive_summarization)

Anthropic describes retaining unresolved issues during context compaction. We test that concern by withholding the successor's action menu when the handoff writer summarizes several open jobs under one word limit. [Anthropic, Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)

Google's TRUE evaluation compares factual consistency judgments against human annotations at the individual-example level. We report paired judgments and the specific errors that change when a reader gets more context. The external labels come from Zhu and colleagues' DiaSumFact dataset. [Google Research, TRUE](https://research.google/pubs/true-re-evaluating-factual-consistency-evaluation/) · [DiaSumFact](https://aclanthology.org/2023.acl-long.377/)
