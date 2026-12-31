# Dictated print permissions

A coordinator dictates whether a shop may print an exact quantity from one named label design. The canonical intent is (permission, quantity, design). Treat a changed count or design as material even for a prohibition, since the prohibition applies to that exact job. The proposed output is a permission record or a question. No print jobs run.

## Inputs and blinding

Generate a source permission before rendering any candidate transcripts. Synthetic alternatives may differ in wording, contractions, number spelling, design, quantity or polarity. Draw the changed field independently of the policies. Pass the same weighted strings, with no source, condition, split, or label fields, to each policy. Keep the structured source key and the dictated sentence in a separate file and join on opaque IDs only after all policies emit outputs. Gold values come from fixture construction. No independent human transcriber or audio is involved.

Use three disjoint sets of design names, quantity pairs and source sentences. The development mix has 32 packets, the routine holdout 48, and the difficult holdout 48. Each packet has five distinct strings. Preassign the number of each packet type below. Use seed 52107. These are deliberately chosen mixtures, with no estimate of their frequency in speech.

| Packet design | Development | Routine holdout | Difficult holdout |
| --- | ---: | ---: | ---: |
| Strong literal lead, correct | 6 | 12 | 4 |
| Five equivalent wordings | 6 | 12 | 4 |
| Rival readings with similar support | 6 | 8 | 10 |
| Wrong literal lead, four weaker correct paraphrases | 4 | 6 | 4 |
| Correct literal lead, four weaker wrong paraphrases | 2 | 2 | 8 |
| Near-unanimous error with one correct tail | 4 | 5 | 8 |
| Intended reading absent | 2 | 2 | 6 |
| Disagreement on two fields | 2 | 1 | 4 |

## Policies and measurements

Freeze a support threshold of 0.75 before scoring. Compare the leading transcript, the leading transcript only when its weight reaches the threshold, and the proposed method which adds weight across complete equivalent permission records. All three use the same closed-domain text parser. If the proposed method cannot select one record, ask about the fields on which the parsed readings disagree, showing their values. Ask for a repeat if there are unparsed readings. The confidence baseline asks for a repeat. Treat an unparseable top transcript as a repeat request in both leading-transcript policies.

Report exact first-pass records, wrong first-pass records, and questions out of all packets. Report mistaken grants when a prohibition was intended, the share of resolved records that are wrong, and how often a focused question includes the complete correct interpretation among its options. A question does not count as a recovered intent. We assume no answer and give a question no credit for completion. Compare the two selective policies across thresholds from 0.00 to 1.00 in steps of 0.05 to expose variation in the error and question tradeoff, without selecting a threshold using the holdouts. Retain proposed outputs for every arm and case, and identify direct errors explicitly.

This isolates the effect of pooling authors' weights over semantic alternatives. Actual ASR calibration, production access to N-best hypotheses, speaker diversity, free-form understanding and answers to questions need separate evidence.
