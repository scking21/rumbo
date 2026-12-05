# Does an item-creation receipt deliver the right scope at handoff?

**Binding an item while handling its source submission delivered the intended scope when the correct item and original source were available.** Across 64 deliberately constructed handoffs, the cooperating writer delivered 24 correct scopes, eight wrong scopes and withheld 32. Ordinary lookup delivered four correct scopes and withheld 60. Its four successes came from the full-quote control. The reader could see the restriction directly in the stored wording. Each arm reused the same four preferences under 16 conditions. The frequencies reflect the selected test conditions. [Reader packets](evidence/packets.jsonl) · [Scored outcomes](evidence/summary.json)

The eight errors all passed the receipt checks. Four occurred because the producer created the intended item during its twin's valid submission. Four occurred because the handoff asked for the wrong, fully valid item. Swapping only the receipt between already-created items was detected in all four trials. A valid link can preserve a producer's choice, including a mistaken choice. It also cannot determine which valid item the downstream task meant to open.

## One decision, two possible scopes

Two different inputs began with “I prefer the soft cover.” One limited the preference to the **pocket field guide**, the other to the **large-print field guide**. Their ordinary abbreviated records held the same quote, summary and broad scope, with distinct opaque item IDs. The downstream reader was asked which object the preference covered. A reader opening the ordinary item saw only these fields:

```text
Stored status — preference
Stored summary — Presentation preference
Stored scope — print materials
Stored quote — I prefer the soft cover.
```

With a matching receipt and the correct source supplied, the reader saw one extra line:

```text
Verified source submission — I prefer the soft cover. Apply that preference only to the pocket field guide.
```

In the misbound-creation control the same target item displayed **the large-print field guide**. Every field needed to validate that wrong source agreed. The reader had no indication it was the twin. A second pair tested the same distinction for window placards and take-home cards. No packet contained both scopes, and no real permission or external action was inferred or executed. [Frozen items](design/items.json) · [Per-packet grades](evidence/graded.json)

## What the producer and reader each need

The supported Claude UserPromptSubmit fields supply the prompt, session and optional prompt ID. The ordinary callback has no Rumbo item ID. The ordinary skill can write items later, and the packaged Codex lookup returns the record's stored quote, status and optional authored reference. Nothing connects an arbitrary later item to an earlier identical fragment automatically. [Provider hook fields](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/types.py#L347-L356) · [Submit payload](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/types.py#L424-L428) · [Normal item authoring](https://github.com/scking21/rumbo/blob/38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a/rumbo/skills/commitments/SKILL.md#L102-L115) · [Normal lookup](https://github.com/scking21/rumbo/blob/38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a/rumbo/scripts/record.py#L4628-L4662)

The research producer adds a specific operation. The cooperating caller passes the item it is creating and the trusted submission it is currently processing. The writer verifies that the item's quoted fragment occurs in that already-identified submission and places a receipt inside the existing optional string `ref` in the same record replacement. The receipt includes the two provider UUIDs, a keyed authenticator for the exact full submission and a separate keyed authenticator for the project namespace, source coordinate and complete item. It carries no raw source text. Committed items keep their original receipt across retries. An existing ordinary item stays unbound after a late attempt to attach evidence. [Research writer and verifier](adapter.py)

At read time, the adapter needs the source payload to be supplied again through an authorized channel. The fixture harness models a cooperating application making selected original events available; the adapter records no extra copy of their text. A receipt alone cannot reconstruct the missing scope. The helper opens the named item using the **real packaged lookup**, verifies its returned fields against the canonical item and authenticates the supplied event before adding its wording. The ordinary reader receives the same visible stored fields. Opaque handles and evaluator labels are absent from both reader packets. The native Codex-only condition supplies no Claude event and returns an ordinary unbound item. This experiment did not establish a host API that retrieves an old submission by its hook prompt ID. [Runner](exercise.py) · [Earlier normal-host contract](../capture-prototype/README.md)

## Lifecycle results

Each condition contributed four handoffs per arm. Conditions sharing a result are grouped below.

| Conditions | Ordinary reader | Cooperative reader | What the trials observed |
| --- | --- | --- | --- |
| Committed, duplicate delivery, lost acknowledgment then retry, retry after an interrupted write | 16 withheld | 16 correct | The receipt and item appeared together. A retry after commit left the record bytes unchanged with one item of that ID. |
| Interrupted before commit | 4 withheld | 4 withheld | The record bytes were unchanged, no target item existed, and real lookup returned `ITEM_NOT_FOUND`. |
| Late ordinary item, missing provider prompt ID, native Codex only | 12 withheld | 12 withheld | The short-quote items remained usable without an authenticated source link. |
| Foreign session only | 4 withheld | 4 withheld | A supplied submission with matching short words in a different session could not recover the source. |
| Original submission restored | 4 withheld | 4 correct | All four initially returned `source_unavailable`. Supplying the original event restored the scope without recreating the record. |
| Changed source payload, changed item status, swapped valid token | 12 withheld | 12 withheld | New text under the old coordinate failed the source check. Changing the item or transferring its twin's token failed the item check. |
| Wrong valid creation, wrong valid item at handoff | 8 withheld | 8 wrong | Both substitutions produced a valid item, event and receipt. All eight rendered the twin's scope. |
| Ordinary full-quote comparator | 4 correct | 4 correct | The complete restriction was already visible in the canonical stored quote. |

The item existed in 60 of 64 lookups per arm, and 56 opened the evaluator's intended item. The changes above therefore reflect more than missing records. The authenticated source itself was displayed in 32 cooperative packets: 24 agreed with the intended task and eight did not. The ordinary arm displayed no supplemental source, including the four cases where the stored full quote was sufficient. All underlying before/after record hashes, lookup outputs, source inventories and receipt verdicts are retained. [Product actions](evidence/actions.jsonl)

## Replay and limits

The [protocol and bank](https://github.com/scking21/rumbo/tree/a1e97677ab46e868c86287f0e96541b0cfdd19e4/experiments/intent-eight-hour/bound-handoff) were posted before implementation. The harness built the local Codex 0.3.18 package from pinned Rumbo Git objects, initialized a disposable canonical record, and ran its actual `validate` and `lookup --item` for each arm and condition. The ordinary write used the skill's direct JSON edit workflow. Its retry behavior belongs to the harness. Faults in the cooperative writer were injected immediately before or after atomic replacement. These are single-writer fixtures with a caller-supplied project namespace and a public test key. They do not exercise power loss, concurrent independent writers, a real provider callback, production key management or host installation.

All 128 reader packets were sealed before scoring. The endpoint was the explicit object phrase present in the exact displayed text. Human comprehension and subsequent action were outside this endpoint. These deliberately abbreviated records favor supplementation. The full-quote control shows how an ordinary record can retain the same restriction. [Packet seal](evidence/seal.json) · [Scorer](score.py)

A fresh verifier independently graded all 128 packets, reconstructed the 120 successful displays from actual CLI fields and authorized source inventory, and checked the eight missing-item responses. It found zero disagreements with the primary grades and verified the pre-replacement, retry and lost-acknowledgment receipts. There were 17 distinct reader texts across the repeated cases. The separate full producer replay also reproduced every sealed byte. [Independent verifier](verify_independent.py) · [Audit receipt](evidence/independent.json)

From this directory in a checkout containing the Rumbo pin and the source-contract packaging harness, run the following with Python 3.9 or newer and Git. The replay rebuilds and opens fresh temporary records without network access.

```sh
python3 -B exercise.py replay
python3 -B score.py replay
python3 -B verify_independent.py replay
sha256sum --quiet -c SHA256SUMS
```
