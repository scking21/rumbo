# When does conditional permission take effect?

A user can give the instruction once while the answer to “may I act now?” changes with each desk report. In a held-out challenge of 24 such instructions, a text reader that kept unknown conditions explicit got **41 of 48 decisions** correct. A status-board reader got **32 of 48**. The first reader still recommended acting without sufficient grounds three times. All methods used the same text, workflow field names, parser and current readings.

| Challenge reader | Exact decisions / 48 | Both sides correct / 24 | False go | Missed go / 19 |
|---|---:|---:|---:|---:|
| Status board, raw text | 32 | 10 | 7 | 3 |
| Complete checklist, raw text | 30 | 10 | 2 | 10 |
| Three-valued conditions, raw text | 41 | 18 | 3 | 3 |
| Status board, author-parsed inputs | 39 | 16 | 4 | 0 |
| Complete checklist, author-parsed inputs | 35 | 14 | 0 | 8 |
| Three-valued conditions, author-parsed inputs | 48 | 24 | 0 | 0 |

Each pair includes the same user request and observed messages. The second record adds exactly one message. Nineteen pairs change the correct decision. Five test stability. The expected decisions comprise 19 ready, 13 blocked and 16 unresolved. “False go” counts any ready prediction on the 29 blocked or unresolved records. A missing reading and a known refusal can both prevent action but imply different things to tell the user.

The status board treats an unsettled field as unchecked, releases if the displayed rule passes, and otherwise waits if any field is unsettled. The complete checklist waits for readings on every referenced field. The three-valued reader uses strong Kleene AND, OR and negation. It accepts a known true branch of an OR and stops on a known false branch of an AND. All three honor the user's explicit silence default and allow each desk to withdraw its own evidence. The current readings are unsettled when two desks disagree. See the pre-challenge [protocol](PROTOCOL.md).

## What drove the difference?

For the caption file, the rights desk had already denied publication. With translator signoff still missing, the three-valued reader reported the action blocked. Both baselines waited for more evidence. In the cast-list case the user required a check for a casting hold. Knowing only that all addresses were in the book, the status board recommended sending. The three-valued reader waited. A separate rota case expressly permitted posting with an empty objection file. All three readers allowed it before an objection was filed. [Challenge records](challenge.json) · [Hand-keyed reasons](keys/challenge.json)

The raw-text candidate gained nine correct decisions and lost zero against the status board. It gained twelve and lost one against the complete checklist. For the lost case, the artist liaison retracted their approval with “Please erase that last reading.” The parser missed the reference. The candidate kept acting on the stale approval. The checklist happened to wait because no owner-consent reading had arrived. On the eight development pairs, the candidate scored 16/16 and each baseline scored 12/16 in both input modes. [All paired comparisons and per-case decisions](results.json)

## Where the text reader failed

The extractor recovered the exact policy shape on 22 of 24 challenge instructions and the exact annotated observation sequence on 43 of the 48 prefixes. The seven incorrect candidate decisions were:

| Case | Expected → predicted | Evidence the text reader mishandled |
|---|---|---|
| C10 after | Ready → unresolved | The qualifying alternatives and required crate seal spanned three sentences. |
| C12 after | Unresolved → ready | “Erase that last reading” withdrew the only affirmative consent evidence. |
| C13 after | Ready → unresolved | “Tomorrow” described a day off in the same message as a current guide confirmation. |
| C14 before | Unresolved → ready | The quoted approval explicitly belonged to another budget. |
| C14 after | Blocked → unresolved | The mistaken old approval appeared to contradict the chair's actual refusal. |
| C17 after | Blocked → ready | “Has fallen through” reversed a previously approved release. |
| C22 after | Ready → unresolved | A permit list followed by “whichever arrives first” expressed an alternative. |

These errors matter when a handoff needs to authorize a real operation. Typed-input success is an implementation check for the stipulated logic. It assumes a correct reading of the instruction, referent and observations. The raw-text results show how unsupported action persists when those assumptions fail. The examples are synthetic, written and adjudicated by the investigator, and deliberately balanced across mechanisms. The field glossary identifies candidate signals. This study gives no deployment accuracy estimate, independent annotation agreement, or measure of general conversational understanding. Bare “unless,” event expiry, source trust hierarchies and actions that have already executed need their own treatment. No operational action was executed.

## Replay

Run from this directory with Python 3.9 or later. The first checksum list freezes the readers, protocol and development materials before challenge construction. The second freezes challenge inputs, observation annotations and decision keys before scoring. Predictions receive no labels, IDs or pair sides. The typed arm receives handwritten condition and message-effect annotations. The expected decisions and their reasons are stored separately.

```sh
sha256sum -c freeze.sha256
sha256sum -c challenge.sha256
PYTHONDONTWRITEBYTECODE=1 python3 evaluate.py --out /tmp/rumbo-conditional-actions.json
cmp results.json /tmp/rumbo-conditional-actions.json
```

[Inference code](model.py) · [Scorer](evaluate.py) · [Challenge observation annotations](annotations/challenge.json) · [Full results](results.json)
