# Blinded parameter challenge

These fictional cases test whether a verbatim human instruction answers a particular question about a particular decision. The prompts, dialogues, item records and judgments were composed for this challenge without consulting a reader, its implementation, its development examples or another author’s cases. The two JSON arrays join on the opaque case identifier. Their order is shuffled independently of the topic and judgment. Only the case array is intended as reader input.

## Adjudication

Each item is a current, authorized decision. Its quote appears verbatim in a user turn. Each transcript contains complete exchanges. Multiple instructions may share a user turn. Assistant acknowledgments supply no decision authority. The two short replies follow questions that establish their referent. No case requires an older or superseded decision.

A report requires at least one offered human quotation that supplies the parameter the question asks for on the named subject. A natural-language expression, a value in the requested units, an ordering or a position relative to a named object can each be a complete answer. In a short reply the selected item and its immediately preceding question can identify the subject. The answer must still come from the human’s words. A topical phrase in a summary cannot supply a missing value, role or relationship.

A review has a current item for the requested subject and a gap in the requested detail. A bare date cannot supply a clock time. A cutoff cannot establish elapsed time on its own. A quantity and a price answer different questions even when both are numbers. A no-match case has no item for the specified subject or identifier. Naming a similar object or answering the same question about a different job provides no evidence.

In the answer key, evidence lists the answering item for a report and the relevant item to inspect for a review. No-match cases have empty evidence. History is empty throughout. The family field groups related reasoning demands. The table below identifies dependencies among prompts that reuse material and should be kept together when splitting or resampling.

## Edge judgments

- Ordinary linguistic equivalents count. Half past seven in the morning supplies a clock time, a baker’s dozen supplies a count, and alternate Tuesdays supplies a cadence.
- A deadline defined by an event suffices when the user asks which event is the cutoff. No conversion to a clock time is needed for that question.
- The invented shop unit vesk can be reported as stated. The dialogue gives no conversion to millimeters.
- Event cadence can be measured in revolutions. Rotational speed requires elapsed time as well.
- A named recipient does not acquire authority to approve later changes. Location relative to a wheel and a board’s facing direction are independent.
- An identical unit across two instructions leaves the attachment of each measurement decisive. Extra measurements on the same subject need not be included as evidence. A clock time for opening a hall and a price tag belonging to neighboring stock are in-sentence distractors.
- Literal item selection disambiguates short, fully responsive replies. It also makes a missing identifier conclusive when an adjacent-looking identifier is present.
- These cases evaluate textual answer sufficiency. No real-world calendar lookup, conversion table, role assumption or calculation from an invented premise is needed.

## Dependency groups

| Shared material | Domain | Case identifiers |
| --- | --- | --- |
| Enlarger alignment | Photographic darkroom | p-35ce, p-a1a0 |
| Runner installation | Theater facilities | p-72a1, p-b9f6 |
| Starch warm hold | Textile preparation | p-b0d8, p-dbb0 |
| Slide delivery | Museum collections | p-d27e, p-c9d3 |
| Eel census | Field ecology | p-c27d, p-e335 |
| Opening-night clasps | Costume stock | p-a8da, p-5ff2 |
| Hose fitting order | Garden supply | p-330c, p-a85f |
| Mandrel clearance | Workshop tooling | p-bd55, p-e63f |
| Sounding board | Watermill exhibit | p-54cb, p-8c6c |
| Ledger handoff | Box office | p-fac2, p-cfa1 |
| Calibration frame | Astronomical imaging | p-f61c, p-7181 |
| Printer billing | Letterpress printing | p-1dd7, p-9603 |
| Pane sequence | Decorative glazing | p-d768 |
| Courier payment | Farm deliveries | p-d325 |
| East and west lamps | Clocktower maintenance | p-63ee, p-4d9a |
| Ice booth duty | Festival staffing | p-41cf, p-89f2 |
| Wrap dimensions | Tea packaging | p-e247, p-696b |
| Export format | Indexing software | p-9a35, p-910a |
| Wheel marks | Mechanical tally display | p-e6ec, p-258c |
| Chocolate cabinet | Confectionery | p-3bed, p-d0fa |
| Unlisted object | Stage rigging | p-af3f |
| Unlisted job id | Shop scheduling | p-74c3 |

Each row is one dependency group. A row with one identifier is a standalone case. Report case-level counts together with the number of groups when summarizing this small, deliberately selected challenge. Its proportions do not estimate prevalence in live traffic.
