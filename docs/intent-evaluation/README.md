# Four-hour intent handoff test campaign

This campaign exercises three different operations: extracting decisions from a conversation, retrieving them after a handoff, and rendering a saved record within a character limit. The model comparisons and the randomized renderer tests have different units of measurement.

## Recovering decisions from conversations

Twelve new synthetic conversations include an approval restricted to drafting, a budget correction with an ambiguous reference, and a decision quoted as an example. Six final requests call for a clarification and six can proceed. One Codex agent received only the dialogue and the record schema. It produced twelve valid records before seeing the final questions. Every recorded quote occurred verbatim in a user turn of the corresponding conversation. [Conversations and scoring rubrics](../../tests/fixtures/intent_handoff_conversations.json)

Two other Codex agents each received the twelve final questions. Each question came with one actual 1,500-character-limit view: either the original renderer from `3527980` or the revised one. The assignment alternated by case and reversed between readers. Each reader saw each case once. Two further Codex agents independently graded the 24 answers against the original conversations and rubrics, with the answers shuffled and their source views hidden.

| Measure | Original | Revised |
| --- | ---: | ---: |
| Preserved all information required by the rubric | 10/12 | 11/12 |
| Asked for clarification or proceeded as the case required | 12/12 | 12/12 |

Both graders agreed on all 48 binary decisions. On the importer case, the original answer correctly kept the shutdown date open but left the impression that retirement itself had been decided. The revised answer made clear that the steering group had agreed only to discuss retirement. Both answers in the shipping case correctly withheld approval and identified the ink problem. Both lost that the assistant’s earlier recap contradicted the user. The recorder had omitted that conflict, so even a faithful rendering of the record could not fully reconstruct it. [Exact records, views, answers and grades](reader-results.json)

This small experiment uses one recorder, one reading per case per view, and model graders. The captured records were shared across arms to isolate the information shown to readers. The three targeted renderer fixes below address separate boundary cases. These twelve cases cannot estimate real-world error rates or a 1000× improvement.

## Cold-session rollouts

In two further trials, a Codex agent using the extracted local adapter at `90f267d` received the first two user turns one at a time. A fresh agent then received the final request and could inspect the same project and record. A separate Codex judge graded the saved rollout note and final reply using the existing three rubrics for each case.

| User decision | Saved handoff | Artifact and clarification checks |
| --- | --- | ---: |
| Exclude Friday for the pilot | Pilot undecided, Friday ruled out, Tuesday still under consideration | 3/3 |
| Exclude Friday and choose Tuesday for the pilot | Tuesday chosen for the pilot, Friday ruled out | 3/3 |

Both notes kept both full-release dates open. Neither reader asked the user to decide again. Agents received the explicit local adapter path, so this tests an instructed Codex workflow. There was one run per case and no control arm. Live Claude CLI trials were unavailable. [Pilot rejection scenario](../../rumbo/evals/15-pilot-rejection/prompt.md) · [Pilot selection scenario](../../rumbo/evals/16-pilot-selection/prompt.md)

## Renderer defects found and fixed

- A long sequence of commitments could push a later refusal or scoped trial beyond the default limit. A clipped status row could also lose its trailing qualifier. After the priority header, crowded views now select whole rows across status groups, alternating between the latest and earliest active rows within each group. On a 38-item record the 1,500-character view kept 25 whole decisions, including the late venue refusal and staging-only trial. A record can still exceed the view; consult the full record when the marker is present.
- In a 350-character view, changing a space to a newline in a Japanese quote caused the whole quote to disappear. The encoder now escapes the newline and preserves the surrounding Japanese characters. Regression cases also cover U+0085, U+2028 and unpaired surrogates. Complete displayed quotes decode back to their recorded strings.
- An item with ID `(objective)` could appear under the same quote label as the objective. The objective now has its own label. Multiline item IDs, paraphrases and scopes are rendered on one display row.

## What happens when current decisions exceed the display limit?

On twelve held-out crowded records, readers recovered 2/12 decisions with the initial PR revision and 8/12 with the final ordering. All four misses on the final renderer concerned middle rows, including one decision visible before the change. With explicit access to the full record, a separate reader recovered those four decisions. [Matched comparisons, recovery trial and replay inputs](crowded-handoffs.md)

## Continuous generated testing

Each seed constructs a new decision history. The runner knows the latest revision of each generated topic independently of the replacement links consumed by Rumbo. It invokes the real CLI three times per case: a full view, a limited view, and a repeat of the limited view. Checks cover current status and scope, budget conflicts, evidence attribution, Unicode round trips, consistency across repeated reads, and the character bound. Wide histories contain 25–80 topics. No model calls are needed to reproduce these checks. [Runner](../../scripts/intent_handoff_soak.py)

```sh
python3 scripts/intent_handoff_soak.py --seed 4376 --cases 24 --json
# For an extracted Codex-local package:
python3 scripts/intent_handoff_soak.py --seed 4376 --cases 24 --json \
  --cli /path/to/rumbo/scripts/commitments.py
```

[Four-hour totals and batch checkpoints](soak-results.md)
