# Ten experiments on what a user meant

Ten agents investigated separate causes of intent errors. Nine of those agents also acted as incoming operators in a frozen six-handoff trial. This branch contains experiment code, inputs where redistributable, per-case outcomes and scoring instructions. Production behavior follows the base commit. [Design and prior work](DESIGN.md)

## Results

| Question | Observed comparison | What matters for Rumbo |
| --- | --- | --- |
| [Which menu did “the second one” refer to?](menu-reference/README.md) | On eight pairs with the same dialogue but different reply targets, two text-only methods recovered both decisions on 0/8. Two methods given the target recovered both on 6/8. | A simple reply link accounted for the gain on this test. The ordinary free-text interface does not supply that link. |
| [Who chooses, executes or signs off?](delegation/README.md) | The clause reader got all three assignments on 32/48 messages. A nearest-person rule got 21/48 and a whole-task rule 5/48. The clause and nearest-person readers each assigned the assistant an unsupported role four times. | Separating the roles helped recover who does the work. It still missed approval and veto language. |
| [Is a conditional permission actionable?](conditional-actions/README.md) | The three-valued text reader got 41/48 actions correct with three unjustified go-aheads. A status reader got 32/48 with seven, and a conservative checklist got 30/48 with two. | Supplying manually interpreted facts brought the logic to 48/48. Extracting reliable facts from ordinary language remains a separate problem. |
| [Which fact should the agent clarify?](clarifying-question/README.md) | When a question was required, accounting for its effect on the decision found the best available question in 49/90 menu–environment settings. Asking about the first unknown did so in 38/90. With the option to proceed, the policy asked on 28/30 menus, and 60 of the resulting 84 menu–environment comparisons had higher expected cost than proceeding. | Results depend on how likely a user is to answer and what the interruption costs. There were six authored briefs and three simulated environments. |
| [Should dictation alternatives trigger a question?](dictation/README.md) | Across 96 authored hypothesis lists, pooling equivalent intents reduced wrong records from 46 to 26 and asked 31 questions. In a separate speech decode, eight pairs with different intended spellings produced identical clean audio. | Pooling can also reinforce a shared error. A homophone may require a question even when the transcript looks confident. |
| [What changes across languages?](cross-language/README.md) | On 640 official Spanish test requests from nine MASSIVE intents, adding 2,048 aligned training translations to 288 labeled English examples raised macro recall from 33.19% to 60.94%. Scrambling the same pairs gave 10.04%. | The additional bilingual supervision helped on average, while 59 previously correct classifications regressed. This measures short-request classification in a single language pair. |
| [Can a preference override a requirement?](preferences/README.md) | Across 288 authored combinations of instruction, shortlist and wording family, the bounds-based policy got 232 outcomes correct. Feasibility-first got 202. The new policy still made four definite hard-constraint violations. | It improved at identifying which missing information to request, while resolving fewer of the 168 settled winners correctly (135 versus 137). |
| [Did the user actually adopt the what-if plan?](hypotheticals/README.md) | A tracker with two scenario frames got 28/28 controlled dialogues. On 18 transfer dialogues it got 10/18, compared with 8/18 for remembering one proposal and 6/18 for ignoring hypothetical proposals. | The eight transfer misses matter for real conversations, where an imagined scenario may end without the exact words the tracker recognizes. |
| [Who belongs to the group the user meant?](membership/README.md) | Reconciling later evidence about past membership gave 34/36 exact outcomes. A frozen-set method got 27 and the live-set method 16. The frozen reader included explicitly excluded people twice. | An instruction can refer to a historical roster or to the literal list the user saw. The experiment supplies time-stamped membership evidence. |
| [Did the agent actually read the saved decision?](evidence-use/README.md) | Nine agents each received the same six tasks with counterbalanced cue wording. They opened the item on **27/27** partial handoffs and **0/27** complete handoffs. Correct actions were **26/27** with the neutral cue and **27/27** with the descriptive cue. | All readers were told the lookup existed. The wording change showed no advantage for deciding when to read. One reader still misread a complete quote. |

## Checks on the evidence

The coordinator authored seven scored delegation prompts separately from that lane's investigator. A separate reader also labeled six of the investigator's messages without their answer key. One transcription error outside that six-message sample was found during the full audit. Both the original and amended totals are available. [Delegation audit](delegation/README.md)

An independent reviewer rebuilt the multilingual predictions from the upstream archive, checked the train/test IDs for overlap and confirmed that masking bridge labels and rotating test labels after cohort selection changed no predictions. A second reviewer reconstructed the clarification totals and confirmed that the nonprivileged policies do not use the hidden environment counts. The repeated menu–environment combinations are related observations. [Cross-language protocol](cross-language/PROTOCOL.md) · [Clarification protocol](clarifying-question/PROTOCOL.md)

The handoff trial recorded lookup calls and answers while agents worked. The released replay checks the frozen assignment, item response bytes, displayed-card digests and independently calculated outcomes. The same model family produced all nine reader sessions. The results establish behavior on six advertised, structured handoffs. [Live trial protocol and trace](evidence-use/README.md)

## Replay

From a Git checkout of the research revision, use Python 3.10 or later on Linux or macOS. The live trial pins the Rumbo reader used during enrollment. Use the published research revision to reproduce it. The default command runs all ten comparisons, using the saved held-out predictions for multilingual scoring and the saved PocketSphinx hypotheses for speech scoring.

```sh
python3 experiments/intent-ten/replay.py
```

To regenerate the multilingual predictions and compare every row, supply the official MASSIVE 1.0 archive. The full acoustic regeneration separately needs FFmpeg with Flite and PocketSphinx 5.0.4. See the individual studies for source hashes and commands. [MASSIVE archive and hashes](cross-language/README.md) · [Speech regeneration](dictation/README.md)

```sh
python3 experiments/intent-ten/replay.py --massive-archive /path/to/amazon-massive-dataset-1.0.tar.gz
```
