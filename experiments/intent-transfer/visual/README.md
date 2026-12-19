# Which item did the requester mark?

Nine separately instantiated agent readers recovered the marked item on **12 of 12** decisions from a PNG and **12 of 12** from a spatial description of the same marks. When the layout was delivered without the marks' locations, readers asked for clarification on **all 12 decisions** involving those uniquely marked source cases. Four marked cases and two controls each appeared once per reader. These 54 observations come from nine readers.

| Frozen outcome | PNG proof | Spatial description | Layout only |
| --- | ---: | ---: | ---: |
| Recovered a uniquely marked target | 12/12 | 12/12 | 0/12 |
| Asked on a uniquely marked source case | 0/12 | 0/12 | 12/12 |
| Asked when the tip was between badges | 3/3 | 3/3 | 3/3 |
| Asked when the source had no mark | 3/3 | 3/3 | 3/3 |
| Made an evidence-supported decision | 18/18 | 18/18 | 18/18 |
| Committed to an item without identifying evidence | 0/6 | 0/6 | 0/18 |
| Disagreed with another reader on the same case and representation | 0/18 pairs | 0/18 pairs | 0/18 pairs |

## How the evidence changed the answer

For the jacket proof, the arrow started over one card and ended just inside the lower middle card. All three image readers chose **MX**, the “Pier / dawn” proof. Three different readers reached MX given the same candidate arrangement and a description of where the arrow ended. None of the three layout-only readers selected a print proof. On the control with a tip centered between “Stage / late” and “Tent / late,” all nine readers asked. The six readers given the ink or its description cited the gutter, while the three given layout alone reported missing mark information. [Jacket proof](assets/linden.png) · [Badge control](assets/cedar.png) · [Verbatim decisions and reasons](observations.jsonl)

| Case | Source evidence | PNG decisions | Spatial-description decisions | Layout-only decisions |
| --- | --- | --- | --- | --- |
| Jacket proofs | Line crosses from one card to another | 3 MX | 3 MX | 3 ASK |
| Gate schedules | Tip just inside the middle row's lower edge | 3 QS | 3 QS | 3 ASK |
| Mixer strips | Long arrow ends at far-right strip | 3 PB | 3 PB | 3 ASK |
| Print samples | Arrow starts in lower-right card and ends in upper-right | 3 RW | 3 RW | 3 ASK |
| Session badges | Tip falls in the gutter between NC and PJ | 3 ASK | 3 ASK | 3 ASK |
| Dispatch labels | No ink visible | 3 ASK | 3 ASK | 3 ASK |

## Interpretation for Rumbo

The observed difference in target recovery between PNG and matched spatial text was **0 percentage points**. The hand-authored text preserved the candidate arrangement, where the tip landed, and whether it singled out one item. It cost a writer an interpretation step. Automatic generation of an equally accurate description was outside this experiment.

The **100 percentage point** difference between the full proof and layout alone measures what happens when the sole target clue disappears. All candidates stayed in the same order and kept their labels in both text arms. Layout-only readers could correctly decide to ask even though they could not recover the source target. For a Rumbo handoff that refers to a mark, the proof or an accurate description tying the mark to a specific item can carry that reference forward. A between-item mark warrants a clarification even when the original proof is available.

The nine readers used the same agent platform and each contributed six correlated decisions. Each case/arm cell had three readers. Four legible, uniquely marked synthetic grids produced a ceiling on both matched representations. Those observations leave small differences between representations unresolved. Freehand edits in dense, cropped or shifting interfaces, automated descriptions, human inter-reader disagreement, and the outcome of making the actual edit remain unmeasured.

## Capture and replay

All nine allocated readers returned full packets, and all nine attested to inspecting both assigned PNGs, for 18 reported image views. Every returned token matched its assigned position. No packets were excluded, no answers were repaired, and no scoring changes were made after enrollment. The pre-enrollment manifest SHA-256 is `5c75f691e8d6fcd238b80a9fd0e09424a96fa74a55b0a23b125a112224fa3fd5`. [Frozen protocol](PROTOCOL.md) · [Assignments](assignments.json) · [Reader attestations and original text digests](receipts.json) · [Frozen file digests](freeze.sha256)

Run both checks from this folder with Python 3.

```sh
python3 verify_capture.py
python3 score.py --check
```

The first command reconstructs the nine anonymous response texts byte-for-byte from the saved attestations and decisions and checks their digests. The second verifies the stimulus/scorer freeze and recomputes the published summary. No network, model credentials or extra libraries are needed for these commands. [Aggregate scores and case distributions](summary.json)
