# Check for a later change of plan

Before relying on a recorded decision, compare it with what the user actually said next. The local `corrections` command highlights some explicit withdrawals and can point back to later mentions. It reads the selected record and a JSON array of user turns on standard input. It does not look for a session, update the record, grant permission or change the automatic Stop hook.

## Try a cancellation followed by a condition

Run this example from the source checkout. The first command creates a temporary folder for the example record.

```sh
demo="$(mktemp -d)"
cat > "$demo/record.json" <<'JSON'
{
  "version": 1,
  "objective": {"text": "Prepare a bulletin", "quote": "Prepare a bulletin."},
  "items": [
    {"id": "lake", "text": "Publish the Lake bulletin", "status": "authorized",
     "quote": "Publish the Lake bulletin."}
  ],
  "checks": []
}
JSON
python3 rumbo/scripts/record.py corrections --record "$demo/record.json" --trace <<'JSON'
[
  "Publish the Lake bulletin.",
  "I revoke approval to publish the Lake bulletin.",
  "Go ahead and publish the Lake bulletin. Only if Finance agrees."
]
JSON
```

The item stays in `pending`. The second turn withdrew approval. The condition in the third turn still needs a person to check it. With the local Codex ZIP, use `python3 /absolute/plugin/scripts/commitments.py corrections --record "$demo/record.json" --trace` with the same input.

## Read the result

Start with `pending`. Each entry has an `item_id` and a short excerpt in `later_named_correction`. Open the complete turn before relying on an excerpt. A later explicit command can supersede a warning, but a partial, differently scoped or qualified restatement can leave it open.

`--trace` adds two lists. Turn numbers start at 1 and refer to the array you supplied.

- `trace` gives the first matching `source_turn` and, when recognized, the last relevant `change_turn` for each eligible item. For the example above, item `lake` has status `review` with source 1 and change 2.
- `mentions` lists later turns sharing a distinctive pair of consecutive words with an item's title or scope. In the example it lists turns 2 and 3. The matcher folds case, ignores some articles and omits pairs shared by multiple eligible items. Questions, quotations and unchanged instructions can all appear here. These links never raise or clear a warning.

| Status | Next step |
| --- | --- |
| `quote_missing` | Supply the original wording if available. Establish who said it separately. |
| `no_named_change` | Check the latest wording yourself, including any later mentions. |
| `review` | Compare the original and later instructions, their actors and their scope before acting. |
| `reaffirmed` | Verify the full restatement in context and any later qualifications. |

The command checks current commitments, authorizations and rejections that dropped a check. Replaced items are excluded. Use [title lookup](TITLE-LOOKUP.md) to follow their replacements.

## What the links can miss

In a local check with 72 independently written synthetic conversations, both the earlier reader and this version flagged only 2 of 36 changed items. Each also flagged one unchanged item. The new phrase links pointed to 31 additional changed items and 51 unchanged ones. These are item counts. A phrase match may be a routine update rather than the turn that changed the decision. The exercise used one author for the labels and does not estimate accuracy on real conversations.

## Limits

Use only relevant user turns you are authorized to review, in chronological order. Include the original quote. Supply 1 to 128 nonempty strings of at most 20,000 characters each and at most 65,536 characters of JSON in total. Keep the output as private as the input.

The explicit reader keeps the final A in “Guide A” so a cancellation does not also flag “Guide B”. It can distinguish dotted names, versions such as 2.1 and 2.10, and amounts such as $1 and $1,000. A letter within a longer name can still be confused with an article. Check the full title and scope.

The reader looks for explicit English phrases. It can miss indirect reversals, mixed instructions, unusual names, exceptions, paraphrases and changes expressed only by pronouns. It can also keep a warning after a genuine renewal, particularly when one turn contains several decisions. Neither a match nor an empty list establishes the current decision. Both `verified_provenance` and `record_changed` stay false. Exit 0 means the report was produced, even with pending items. An invalid record or input returns 2.
