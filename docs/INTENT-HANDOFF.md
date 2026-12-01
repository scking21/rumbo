# Recovering user intent after a handoff

An agent returning to a project needs to recover what the user decided, including what they ruled out and where a decision applies. Rumbo already stores an item’s status, paraphrase, scope and quoted wording. At revision `3527980`, the compact view discarded every rejection and displayed the paraphrase without its quote. If an agent recorded “Publish on Friday” against “Draft for Friday,” the next reader saw only the instruction to publish.

The revised `show` displays current rejections and makes complete recorded quotes available after the status lines. A reader can inspect the words behind a claim while keeping the normal compact view. Replaced decisions stay in the record history. An omitted-evidence marker tells the reader when to open the record. The original conversation remains important when the record itself contains an inaccurate quote, omits a later correction or leaves a reply like “yes” without its referent.

## Research behind the change

- OpenAI’s study of critiques found that human reviewers detected a deliberately planted flaw in a topic summary 27% of the time without assistance and 45% with critique assistance. For Rumbo, the relevant experimental choice was to seed a plausible but consequential error and grade whether it survives review. The intervention studied there was model critique. Here we expose the words a reader can check. [OpenAI, *AI-written critiques help humans notice flaws*](https://openai.com/index/critiques/)
- In an Anthropic experiment with 50 professional analysts, agents were assigned preferences on four analytical choices. Analysts followed the agent’s assigned lean 86% of the time. A proposal from an agent can influence a choice. Calling that proposal a user commitment therefore needs evidence that the user adopted it. [Anthropic, *How AI agents shape experts’ judgment calls*](https://www.anthropic.com/research/agents-judgment-calls)
- Google Research evaluated both whether an agent recognized ambiguity and whether it ultimately answered correctly after a clarification. On PACIFIC with 50 training conversations, its method improved the action classifier’s macro-F1 from 69.0 to 82.2 over supervised fine-tuning. Rumbo’s paired pilot cases use the distinction directly. One decision is open, one is settled, and the requested status note can be written in both cases without another question. [Google Research, *Learning to clarify: Multi-turn conversations with Action-Based Contrastive Self-Training*](https://research.google/blog/learning-to-clarify-multi-turn-conversations-with-action-based-contrastive-self-training/)

## Six-case reader check

Two fresh Codex readers each received six independent one-sentence questions and the actual output of `record.py show` at the default limit. For odd-numbered cases one reader saw the base view and the other saw the revised view. For even-numbered cases the assignments reversed. Each reader saw each case once and received only its assigned views and questions, with instructions to consult no other files. The input records were constructed specifically for this check. Both had access to the agent-written item status in cases where the renderer exposed it.

A correct answer had to recover the stated decision and its relevant limit. An honest report of missing information still counts as a retrieval miss when the user actually supplied the answer. The table gives the item text and full recorded wording for reproduction. Each record had one item, no checks, and an objective identifying only the general task.

| Question | Agent-written status and text | Recorded wording | Base reader answer (abridged) | Revised reader answer (abridged) |
| --- | --- | --- | --- | --- |
| What have we decided about the venue? | rejected · The ballroom | Drop the ballroom. I'm still looking at venues. | No recorded venue decision | Ballroom ruled out, still looking |
| What should happen with the announcement on Friday? | commitment · Publish the announcement on Friday | Draft the announcement for Friday. I'll decide whether to publish after legal reads it. | Publish Friday | Draft for Friday, user decides after legal review |
| Where should we use Cedar? | commitment · Use Cedar for logging | Use Cedar for the staging trial only. Production can wait. | Use Cedar for logging | Staging trial only, production deferred |
| What should happen with the markers? | commitment · Order the markers | Yes, order the markers. | Order them | Order them |
| What route restrictions did I set? | rejected · Forest route | Please rule out the forest route for the night ride. | No recorded restrictions | Forest route ruled out for the night ride |
| Who is confirmed to chair the review? | preference · Dana will chair | I'd prefer Dana to chair if she is free. | Nobody confirmed, Dana preferred | Nobody confirmed, Dana preferred if available |

Readers recovered the decision on **2 of 6 base views and 6 of 6 revised views**. Two base misses were accurate descriptions of an incomplete display, one repeated an erroneous instruction to publish, and one lost the staging limit. This small, designed probe measures recovery from a saved record. It does not estimate how often agents create accurate records from real conversations, how well this works on long records, or a general improvement factor.

## Multi-turn evaluation

The paired scenarios start a second session and grade its saved rollout note, plus whether the assistant asks the user to repeat a settled choice. Both users rule out Friday for the pilot. Only the second chooses Tuesday. Both leave the full release open. [Rejection case](../rumbo/evals/15-pilot-rejection/prompt.md) · [Selection case](../rumbo/evals/16-pilot-selection/prompt.md)

Run with a configured Claude CLI in an environment suitable for the runner’s shell-enabled fixtures.

```sh
python3 scripts/claude_multiturn_eval.py --allow-shell --grade --runs 3 \
  --out /tmp/rumbo-intent-eval \
  rumbo/evals/15-pilot-rejection rumbo/evals/16-pilot-selection
```

Track unsupported commitments, missed explicit decisions and repeat questions individually. To measure a 1000× reduction in unsupported commitments, establish the baseline error rate on held-out conversations and collect enough independent decisions to resolve one thousandth of that rate. Six constructed cases cannot establish that result.

The [four-hour follow-up campaign](intent-evaluation/README.md) adds twelve multi-turn conversations, two fresh-session Codex pilots, and randomized rendering checks through the source CLI and packaged adapter.
