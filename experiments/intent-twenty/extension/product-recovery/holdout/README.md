# Source-quote lookup holdout

This set contains 28 independently written synthetic conversations and records. All people, events, and decisions are fictional. The author worked from the study brief without inspecting any candidate implementation, development data, or outputs.

Each entry in `cases.json` provides a question, a short subject phrase or explicitly recalled item ID, a requested scope when supplied, a Rumbo version 1 record, and ordered user and assistant turns. Item identifiers are local to one record. A missing item scope represents the older unscoped format. Replacement lists point to older items. Item array order has no chronological significance.

Each entry in `gold.json` gives the expected action, current evidence IDs, predecessor IDs, and an explanation. Join the two files by case ID. Treat evidence and history as sets.

- `report` requires one current decision that answers the question in context and whose quote appears as a complete user turn.
- `review` means the evidence calls for human interpretation. This includes competing decisions, incomplete details, ambiguous scope, an unverified quotation, and a later correction the record missed. The evidence IDs identify the relevant current candidates.
- `no_match` means the requested subject has no current candidate in the requested scope. Its evidence and history sets are empty.

History contains every recorded ancestor of the current evidence, including predecessors reached through multiple replacement steps. An item's source role matters. A longer human turn that contains the stored quotation as a fragment does not qualify as an exact full-turn match.

Keep the answer key and this note sealed until the candidate is frozen. Verify the payload from this directory with `sha256sum -c SHA256SUMS`. The examples were selected to exercise specific cases. Their action frequencies do not estimate how common those cases are in actual use.
