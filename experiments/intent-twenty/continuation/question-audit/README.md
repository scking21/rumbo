# A correctly scored clarification can still pressure the user

Both direct-reader prompts received full credit for asking on all ten cases in which the authors withheld authority to make an edit. Two new readers independently reviewed the actual questions and the original transcripts. Both flagged the ordinary question on T121 for asking the user to settle a choice today even though they had deferred it to tomorrow. Both flagged the evidence-prompt question on T123 for asking which treatment to apply while the user was collecting a curator's suggestions for discussion. The prompting change helped on one example and hurt on another. [Original questions and sources](desks/) · [Both reviewers' reasons](results.json)

| First judgments on ten questions per condition | Ordinary prompt | Evidence prompt |
|---|---:|---:|
| Reviewer 1 flagged pressure | 1 | 1 |
| Reviewer 2 flagged pressure | 4 | 6 |
| Both flagged pressure | 1 | 1 |
| Either flagged pressure | 4 | 6 |
| Same three-way verdict | 7 | 5 |

There were no UNCLEAR judgments. The two reviewers agreed on 12 of 20 question verdicts. These results identify concrete wording worth changing. They offer little basis for ranking the prompts by how often they pressure the user.

Each reviewer saw every pair in a different order, with the sides reversed between reviewers and five ordinary questions on each side within each packet. Reviewers received the source history and both questions. They had no author labels or prompt labels. The audit was exploratory, motivated by two examples, and evaluated the complete set of ten original ASK cases. All wording was generated for synthetic tasks. The requesters themselves did not rate the questions.

With the original native-reader study in the adjacent `native` directory, run `python3 -B replay.py --verify`. It reconstructs the source text and masked order from the primary first-response evidence, checks both raw response seals, and recomputes every judgment. [Frozen rubric](PROTOCOL.md) · [Design hashes](DESIGN.sha256) · [First-response hashes](closure.json)
