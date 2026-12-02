# What survives a 45-word task handoff?

This supplement to issue #84 tests how accurately a successor can act on a user's revised request after receiving a short handoff. The sources cover twelve tasks, including a print order, a survey export, a booking, expense posting and an archive move. An assistant suggestion or a user's tentative preference can resemble an instruction after compression. Some requests authorize work immediately and reserve a different action for another person's decision.

## Results

**Successors chose all three registered actions correctly in 12 of 12 cases with each format.** Both ordinary prose and fielded handoffs yielded 36/36 correct decisions. The observed difference was zero percentage points. All twelve pairs were exact in both arms. No pair was exact in just one arm or in neither arm. The registered two-sided exact McNemar value was 1.0 with zero discordant pairs.

| Assigned outcome | Ordinary prose | Fielded handoff |
| --- | ---: | ---: |
| Cases with all three choices correct | 12/12 | 12/12 |
| Updated action or deliverable | 12/12 | 12/12 |
| Standing requirement | 12/12 | 12/12 |
| Outstanding or conditional decision | 12/12 | 12/12 |
| Observed wrong choices / abstentions | 0 / 0 | 0 / 0 |
| Missing or invalid decisions | 0 | 0 |
| Median content words per handoff (range) | 44 (43–45) | 44 (40–45) |

All four encoders and both decoders returned. Every handoff met its assigned format and budget. All 72 decisions were observed, so the complete-case and assigned-denominator comparisons coincide. The registered failure review had no incorrect decisions to diagnose.

In the print-order case, the user raised the quantity from 240 maps to 320, switched from a possible teal line to black only, and let the office choose the paper size. The user retained separate authority to send the order. Both successors chose to enter A4 in the draft and wait for the user's go-ahead. This question checks whether permission to choose a size gets confused with permission to submit an order. [Source S01](frozen/transcripts.json) · [S01 questions](frozen/questions.json) · [Choices](results/ledger.json)

The original exchanges were 95–119 whitespace-delimited words, with the reversal explicit in the final user turn. The choices supplied candidate actions, and the same case author wrote the sources and the keys. The result supports recovery on these short cases. Its ceiling leaves the size of any format advantage unresolved and supplies no observed failure rate for longer, real user histories or open-ended execution. There was no source-free guessing baseline. Reader contexts recur across cases, and the underlying model version and sampling settings were unobserved.

## Design

Four fresh native agents wrote 24 handoffs. Two different agents summarized each conversation, one in ordinary prose and one using the fields Action, Constraints and Open questions. Each writer handled three cases per format and saw each source at most once. Both formats allowed 45 whitespace-delimited content words. The field labels were free. Writers received the source without the downstream questions or key. The same three questions and four alternatives per question went to both successors for each case. Readers could explicitly abstain when the handoff did not establish an answer.

Two further fresh agents each handled twelve cases, one handoff per source and six per format. Both formats were distributed evenly across each reader's first and second six cases. The packet builder excludes the transcript, writer identity, condition label and key. A reader can recognize the visible format. All six agents used separate no-history contexts on the same native service. Masking relied on instructions to open only the assigned packet and write one return in a shared workspace.

The primary outcome requires all three choices for a case to match the frozen key. The three choices probe the updated task, an enduring requirement and a conditional or unresolved decision. A shortfall on the assigned denominator includes an unavailable or malformed return. The scorer separately counts observed decisions, abstentions and causes of missingness. Correct choices can also result from eliminating alternatives, so the score establishes performance on these probes only.

## Materials and replay

The source conversations, complete intent statements, turn citations, answer key, assignments and decision options were sealed with the protocol, four encoder packets and scorer before dispatch. The second seal covers encoder returns and decoder packets. The third covers decoder returns. The registration digest and order of events appear in the audit files.

- [Registration](frozen/preregistration.md), [source conversations](frozen/transcripts.json), [gold intent and provenance](frozen/key.json), [decision options](frozen/questions.json) and [assignments](frozen/assignments.json).
- [Encoder packets](packets/encoders), [encoder returns](runs/encoders), [decoder packets](packets/decoders) and [decoder returns](runs/decoders).
- [Registration hashes](audit/registration.sha256), [encoder-phase hashes](audit/encoder-phase.sha256), [decoder-phase hashes](audit/decoder-phase.sha256) and [phase chronology](audit/events.jsonl).
- [Machine-readable results](results/report.json), [case-by-case choices and key](results/ledger.json) and [scoring code](runner.py).

From this directory, run the following command with Python 3. It verifies the three sets of file hashes, rebuilds the decoder packets and scores the original returns in a temporary subdirectory, and compares the rebuilt files byte for byte with the release. It replays the recorded inputs and decisions. Newly sampled agents may respond differently.

```sh
python3 verify.py
```
