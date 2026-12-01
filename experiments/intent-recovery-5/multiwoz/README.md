# Evidence from travelers’ own words in MultiWOZ 2.2

At 1,500 characters, the frozen source renderer preserved the annotated user turn for 891 of 896 final-slot questions. A chronological tail containing both speakers preserved it in 845 cases. A user-only tail preserved it in all 896. Every eligible dialogue’s complete user-only history fit the budget.

MultiWOZ contains written, human-to-human role-play about travel and reservations. This test used both official 2.2 test shards, pinned at commit `fe0c8e65cfcd8462bd33c86e35f21addc84ca82b`. The authors document the final state aliases, slot-specific span offsets and separate annotations for copied values. [Dataset](https://github.com/budzianowski/multiwoz/tree/fe0c8e65cfcd8462bd33c86e35f21addc84ca82b) · [Annotation schema](https://github.com/budzianowski/multiwoz/blob/fe0c8e65cfcd8462bd33c86e35f21addc84ca82b/data/MultiWOZ_2.2/README.md) · [MultiWOZ 2.2 paper](https://aclanthology.org/2020.nlp4convai-1.13/)

## What a success means

Each question names a domain and slot, such as the train’s departure time. The renderer receives only the question, an empty record and the original role-labeled turns. The scorer looks for a complete, correctly attributed user turn with the original index and exact utterance. That turn must carry an official span for the named slot whose character offsets recover a value in the slot’s final state. The scorer accepts spans only from the final run of that value. Full dialogue recovers every eligible label by construction.

The two tails start from the end and pack complete turns until the next older turn exceeds the budget. Both use the same encoding and turn numbers as the candidate, with the entire character budget available for evidence. The candidate also uses space for its header and omission marker. The study evaluates what evidence a reader can see. Understanding the request, weighing an assistant’s recap and producing the right action would each require a separate assessment. [Frozen protocol](PROTOCOL.md)

| Original evidence retained | Cases | Source renderer | All-role tail | User-only tail |
| --- | ---: | ---: | ---: | ---: |
| A final-value user turn, one slot per eligible dialogue | 896 | 891 | 845 | 896 |
| Same measure, full all-role text exceeds budget | 237 | 232 | 186 | 237 |
| Both earlier and final user turns for a changed slot value | 139 | 136 | 108 | 139 |
| Both turns for changed values, full all-role text exceeds budget | 72 | 69 | 41 | 72 |

The source renderer gained the final evidence in 48 dialogues where the all-role tail missed it and lost it in two where that tail retained it. Both missed three. Against the user-only tail the source renderer lost five and gained zero.

The 1,000 test dialogues contained 1,754 eligible dialogue-slot combinations. Of those dialogues, 896 qualified. A SHA-256 ordering selected one eligible slot per dialogue before scoring. The secondary analysis includes all 139 qualifying state changes in 129 dialogues. Both the old and final annotated slot values have directly spanned user wording, and their values are disjoint under case and whitespace normalization. Most changes concern restaurant cuisine (85) or reservation time (39). A changed request may follow a lack of availability or a new task. The annotation does not identify which changes are corrections to an agent’s misunderstanding.

These data favor the user-only comparator on this outcome. The primary outcome requires an explicit slot-value span in a single user turn, and even the longest eligible user-only history fit. A reader might still need context to interpret that turn. Cross-turn assent, delegation, authorization, unspoken context and values supplied only by an assistant fall outside eligibility. MultiWOZ’s annotators and state labels also impose their own decision about which spans count as slot mentions.

## Reproduction

Run from this directory with Python 3.9 or later. The evaluator checks the candidate SHA-256 and both data checksums. Use a cache outside the repository. A second run from a fresh download reproduced both results files byte for byte under a different Python hash seed.

```sh
python evaluate.py \
  --cache /tmp/multiwoz22-test-fe0c8e65 \
  --candidate /path/to/experiments/intent-recovery-5/candidates/capture.py \
  --out /tmp/multiwoz22-results
```

The released result rows contain original dialogue IDs, slot IDs, zero-based turn IDs, stratum flags and binary outcomes. They contain no utterances or raw slot values. [Evaluator and pinned downloader](evaluate.py) · [Aggregate counts](results/aggregate.json) · [Per-case identifiers and outcomes](results/cases.jsonl)
