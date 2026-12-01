# Questions for the ten experiments

This series starts from Rumbo main at `33e4da4`. The earlier five-way study changed how a reader receives evidence. The correction study changed handoff guidance. The follow-up tested search with a former title, stale owner reviews, board ordering, backup restoration and evaluation of missing archives. We checked the prior studies and the follow-up before choosing the following questions. Novelty here refers to this project's published experiments. [Five-way study](../intent-recovery-5/README.md) · [Correction study](../correction-reconciliation/README.md) · [Follow-up PR #81](https://github.com/scking21/rumbo/pull/81)

| Experiment | Intervention to test | New question |
| --- | --- | --- |
| Menu references | Bind a reference to the options in the turn it answers | Which option did “the second one” select when two menus differ? |
| Delegation | Track choice, execution and signoff separately | Can an agent tell which part of a task the user delegated? |
| Conditional actions | Evaluate required events and missing observations | Has a conditional permission become actionable? |
| Clarifying questions | Estimate how one answer changes the next decision | Which missing fact is worth asking about first? |
| Dictation | Compare interpretations of alternate speech transcripts | How often does asking about a consequential disagreement improve the decision? |
| Preferences | Separate mandatory constraints from ranked preferences | Can a choice satisfy a hard limit while honoring softer trade-offs? |
| Hypotheticals | Track whether a proposal is inside an imagined scenario | Does work return to the real plan after a what-if discussion? |
| Cross-language intent | Compare classifiers using parallel virtual-assistant requests | What happens when requests use a different language from the labeled examples? |
| Group membership | Bind a plural instruction to a point in time | Which items does an instruction cover when membership changes? |
| Optional evidence reads | Change how an available lookup is described | Do native agents actually open the item, and does the action they select improve? |

The lanes use different tasks, denominators and sources of evidence. Each reports its own comparison. The ten agents work independently on the study they design. For the final experiment, the other nine can also contribute observed tool-use sessions under a fixed protocol.

## Research behind the comparisons

OpenAI's Model Spec describes a trade-off between asking a question and acting with incomplete information. Google Research trained dialogue systems to ask clarifying questions and evaluated the usefulness of the resulting interaction. The question-selection lane takes a narrower measurement: whether one answer changes the best feasible next decision in a specified task. [OpenAI Model Spec](https://model-spec.openai.com/2025-12-18.html) · [Google Research, Learning to Clarify](https://research.google/pubs/learning-to-clarify-multi-turn-conversations-with-action-based-contrastive-self-training/)

Anthropic recommends evaluating the tools an agent actually calls as well as its final task outcome. The evidence-use lane logs real calls to Rumbo's item reader along with each operator's selected action. [Anthropic, Writing effective tools for agents](https://www.anthropic.com/research/writing-tools-for-agents)

Amazon Science's MASSIVE dataset includes parallel virtual-assistant requests labeled for intent and slots. The cross-language lane uses held-out public examples so that its investigators do not write the requests they grade. [Amazon Science, MASSIVE](https://www.amazon.science/code-and-datasets/massive)
