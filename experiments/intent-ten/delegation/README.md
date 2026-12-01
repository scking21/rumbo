# Who chooses, who does the work, and who can stop it?

Binding people to individual actions recovered all three roles on **32 of 48 messages**. Assigning the closest person to each job word recovered 21. Assigning one lead to every job recovered five. Execution showed the largest gain over the closest-person rule, from 30 to 39 correct assignments out of 48.

| Held-out outcome | One task lead | Closest person | Action and clause |
|---|---:|---:|---:|
| All three roles correct, out of 48 messages | 5 | 21 | 32 |
| Both messages fully correct, out of 24 contrast pairs | 2 | 10 | 15 |
| Correct role answers, out of 144 | 87 | 111 | 126 |
| Wrong named holder, out of 144 | 49 | 22 | 6 |
| Named someone on an undetermined role, out of 41 | 3 | 3 | 0 |
| Withheld an answer with a known holder, out of 101 | 8 | 10 | 12 |
| Assigned the assistant an unsupported role, out of 144 | 14 | 4 | 4 |
| Identified the explicit approver or veto holder, out of 11 | 1 | 7 | 7 |

The closest-person and action-based readers got the same seven named approval holders right. Both reversed giver and recipient in “when Sol gives you permission to register.” Both missed the right to block a shipment in “You can stop the shipment if it fails inspection.” The higher overall approval score for the action-based reader came from recognizing both explicit waivers. Thirty-five messages gave no approval information.

The action-based reader solved both “The typeface choice is yours. Leave printing the label sheets to Leon” and the variant assigning the choice to the user. It also recovered all six same-owner controls. Its six wrong assignments included making “Friday” the installer from “You will have to install it by Friday.” It returned no executor for “I'll put them in the ground,” and scored zero complete messages in community planting. The one-lead baseline alone got both gardening messages with “The choice of variety is mine/yours” right. Withholding a known answer measures the potential cost of an unnecessary clarification if that identity is needed. No user was asked a follow-up question.

## Design and verification

Eight development messages cover venues and scheduling notices. The test uses eight other scenario families with three matched pairs each. Each rule sees only one user message. The scoring key identifies the chooser, executor and explicit holder of approval or veto rights. A named right records who can authorize or block action. It gives no evidence that approval has occurred. All messages and keys are synthetic and hand-written by the reader author. A separately blinded agent agreed with the frozen reference on **18 of 18 roles** across six messages from different families. The pairs deliberately change assignments and should be evaluated together. Results measure these deterministic rules and these messages. [Protocol](PROTOCOL.md) · [Visible messages](cards.jsonl) · [Blind check](blind-audit.json)

Review of all 48 keys after the first run found one transcription error. “The fabric choice is yours” had been keyed to the user. Correcting the chooser changed the three exact-message scores from **6, 20, 31** to **5, 21, 32** in table order. The source messages and all three readers stayed fixed. The results include both sets of totals, the amendment, and per-card predictions. [Frozen key](reference.json) · [Amendment](reference-amendments.json) · [Measurements](results.json)

Run `python3 evaluate.py` from this directory with Python 3.10 or later. The script verifies input hashes, recomputes predictions from visible text, and checks the stored results byte for byte. It uses the standard library. The two earlier study trees examined source wording, lookup, and correction history. This test holds all three fixed and changes who has each job within one user turn. [Readers](readers.py) · [Scoring script](evaluate.py)

## Independently worded probes

The coordinator supplied eight new venue requests before running the frozen readers. The scored outcome was whether both the chooser and the person doing the work were correct. One request for “your pick” could ask for a recommendation without transferring the decision. It was set aside before predictions were opened. On the seven scored requests, the single-lead baseline got **2/7**, the closest-person rule **4/7**, and the clause-based reader **6/7**. The latter withheld both roles on “Don't choose the venue. That part is mine. The booking, on the other hand, is yours.” Two probes explicitly named the approver. The closest-person and clause-based readers identified that person on both. These are new phrasings in a domain the investigators had already considered. [Prompts and reference pairs](role-probe.json) · [Individual predictions](probe-results.json)

From this directory, run `python3 independent_probe.py` and compare the output to `probe-results.json`.
