# Recover an older instruction by its actual reference

A reader that kept only the latest proposal lost earlier recommendations explicitly accepted by the requester. We changed the lookup to follow a unique earlier proposal ID in the same project, while preserving the existing speaker, date, delegation and withdrawal checks. An unrestricted index tested the cost of using any matching ID. [Frozen policy](candidate.py) · [Registered comparison](PROTOCOL.md)

| Evidence set | Cases | Most recent proposal | Unrestricted lookup | Scoped lookup |
| --- | ---: | ---: | ---: | ---: |
| Twelve generated families | 28,800 | 27,538 | 28,800 | 28,800 |
| New hand-authored cases | 22 | 18 | 15 | 20 |
| Exact references on 12 answerable hand cases | 12 | 10 | 10 | 11 |
| Unsupported actions on all 22 hand cases | 22 | 2 | 6 | 1 |

The generated cases supplied valid reference IDs. Both indexed policies recovered all 1,262 missed decisions there. The independent author also tested future references, duplicate IDs, ordinary assignments, withdrawals and wrong projects. Scoped lookup fixed two of the original reader's errors on that packet and introduced zero new action errors. Unrestricted lookup made six unsupported decisions. [All generated errors](generated.json) · [Independent decisions and named families](independent.json)

One gain came when a requester accepted an older Slate recommendation after its author had suggested Indigo. Another came when two proposals carried the same reference but recommended different queues, and the reader correctly asked. The two remaining errors both involved independently worded instructions. The reader missed a natural-language acceptance of an older Rowan proposal. It also kept Indigo after the requester explicitly canceled the selection. These failures expose the controlled-language parser shared by all three policies. [Source notes](holdout/cases.json) · [Author's intended decisions](holdout/gold.json)

The implementation and scoring contract froze at 4:19:25 p.m. Central. A separate writer froze the 22 hand cases at 4:20:50 p.m. The packet reflects one writer's deliberately chosen cases and the generator uses twelve related families. These are deterministic readers. The measured difference does not estimate effects on a deployed model or the frequency of this error in real messages. [Registration](registration.json) · [Author's design](holdout/design.md)

Both generator passes and all independent-packet replays produced identical result bytes. From this directory run `python -B evaluate.py generated | cmp - generated.json`, `python -B evaluate.py independent | cmp - independent.json`, and `sha256sum -c SHA256SUMS`. The evaluator verifies the frozen source digest before loading the original reader. [Replay evidence](replay.json)
