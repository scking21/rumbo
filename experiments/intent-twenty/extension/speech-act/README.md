# Can a queue mention authorize a new draft?

The original rule routed a new draft to Indigo when its owner said only, “Indigo was the queue that handled the previous shipment.” Requiring language that selects a queue made the rule ask for the missing decision. On 24 independently written hand cases, the revised rule made **four fewer unsupported routing decisions and five more unnecessary requests for clarification**. Exact correctness fell from 15/24 to 14/24. A simpler imperative-only rule gave the same 24 actions as the revised rule. [Original diagnostic](counterexample.json) · [Hand cases](cases.jsonl) · [Scores by case](scores.json)

## Where the decision changed

The owner of the stall map said, “I picked Indigo for last year's map, if that's any help.” The original rule took that as the current route. The revised rule asked, correctly. In the paired row the owner said “this year's map” in place of “last year's map.” That authorizes Indigo. The revised rule still asked. The paired rows expose both the reason to add a gate and the cost of its language restrictions. [Cases sa02a and sa02b](cases.jsonl) · [Author’s reasoning](gold.jsonl)

| System | Correct / 24 | Correctly named queue / 15 | Correctly asked / 9 | Unnecessary questions | Unsupported actions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original scoped rule | 15 | 11 | 4 | 2 | 7 |
| Speech-act gate | 14 | 5 | 9 | 7 | 3 |
| Imperative-only gate | 14 | 5 | 9 | 7 | 3 |
| Always ask | 9 | 0 | 9 | 15 | 0 |
| Two blinded model readers combined | 24 | 15 | 9 | 0 | 0 |

The revised gate fixed five cases and lost six that the original got right. Both were right on nine and wrong on four. The revision eliminated all five decisions to name a queue where the answer required clarification. Among cases with an authorized queue, wrong destinations rose from two to three. Across 12 matched contrasts the original got both members right on three pairs and the gate on two. Each blinded model reader received a different member of every pair. Both readers scored 12/12. The two desks measure agreement with the authored decisions on disjoint rows. There are no repeat judgments per row and no user or production outcomes. [Answer ledger](scores.json) · [Reader one](one-answers.jsonl) · [Reader two](two-answers.jsonl)

If every wrong route has cost R and every unnecessary question costs Q, the observed hand-case losses are 7R + 2Q for the original and 3R + 7Q for the gate. The gate has lower loss when R exceeds 1.25Q. A policy that always asks has lower loss than the gate when R exceeds 8Q/3. No cost ratio or population frequency was measured.

## Which meanings still escaped the gate

| Cases | Evidence in the hand history | Revised outcome |
| --- | --- | --- |
| sa02b, sa07a, sa10a, sa12b | A current-year choice, an unconditional choice expressed with “even if,” an explicit commitment after “I'd go with,” and “Into Pearl with this label draft, please.” | Asked despite a supported queue on all four. |
| sa03a, sa04b | The owner affirmed a quoted checklist in the next message or said “Settled on that one” about a preceding proposal. | Asked for both queues. |
| sa06b | A requester authorized a colleague to choose the queue for this seed-list draft in ordinary language. | The inherited delegation parser missed the grant and asked. |
| sa05b | The same owner said “Wait, switch the gutter diagram to Maple” after selecting Rowan. | Kept Rowan. The selection gate missed the correction. |
| sa08a, sa11a | The owner accepted a colleague's description of old practice or confirmed a colleague's proposed correction in a later message. | Kept the earlier queue in both cases. |

The five repaired hand cases were a historical choice, an unresolved thought, an unmet condition, an informal recommendation, and a question about queue eligibility. A question was correct in each. The rule still missed committed declaratives, cross-message acceptance, and an irregular imperative. These rows were retained after opening the key. No candidate was retuned on them. [Public inputs](cases.jsonl) · [Independent outcomes and rationales](gold.jsonl)

## Regression on the original generated families

| Seed panel | Histories | Original correct | Gate correct | Imperative-only correct | Always-ask correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previously used development seeds | 4,800 | 4,562 | 4,562 | 4,358 | 1,142 |
| Four fresh seeds selected before the hand set opened | 9,600 | 9,191 | 9,191 | 8,808 | 2,271 |

The original and revised rules chose the same action and cited the same evidence IDs in all 14,400 generated histories. On the fresh seeds, both got 6,920 of 7,329 queue-bearing cases exactly right with sources and asked 409 unnecessary questions. The simpler gate lost 383 additional fresh cases, all in the quotation family, where the richer gate can recognize a requester explicitly adopting a quoted queue. The unchanged generated score and the decrease on hand cases coexist because the generator uses a bounded set of phrases for assignments and adoptions. Each seed uses 200 histories for each of 12 families. The original held-out development seed 120260602 reproduces the previously observed 2,278/2,400. [Per-seed and per-family results](scores.json) · [Verbatim frozen generator](source_experiment.py)

## Design, timing and evidence

This was an exploratory follow-up selected after an auditor observed the Indigo error. That diagnostic was known while writing the gate. The owner and peer variants replay separately from both evaluation denominators. The archived probe retains the original source ID N191, wording, speaker, project Saffron Hill, date, request and prior reader outputs. [Preserved counterexample](counterexample.json)

The treatment changes the extraction of queue-bearing selections. It looks for affirmative imperative, commitment and current-choice wording. It treats negation, reports, proposals and conditional cues conservatively, with a limited exception for explicit adoption. It reuses the frozen policy's owner, project, delegation, current-request handling and evidence logic. The imperative-only control uses the same state machinery with a narrower selection rule. The always-ask control reads no content. [Gate and controls](gate.py) · [Original source](source_experiment.py)

A fresh author received the routing rule, topic and target case count. They had no candidate code, earlier results, or development transcript. The author froze 24 public rows across 12 pairs and a separate key at 22:29:25 UTC. Each contrast changes one note field and the expected action. The gate implementer froze the algorithm, original source copy, endpoints and regression seeds at 22:29:40 UTC before opening either authored file. The implementer knew the author was writing a speech-act test. The author did not disclose row contents before freeze. The key comes from one author. [Author’s receipt](receipt.sha256) · [Study registration](registration.json) · [Gate receipt](gate-freeze.json)

Two fresh model readers each received 12 prompts as unlabelled desk rows. The assignment uses a salted hash to order pairs, alternates which member goes to each desk, removes pair and outcome labels, and separately shuffles the final order. The readers were instructed to use only their own desk, name an authorized queue or answer ASK, and supply a short rationale. Neither had policies, keys, scored examples or the other desk in its prompt. Their output files were sealed together at 22:30:23 UTC. Masking was procedural in a shared workspace. The exact decisions receive an action grade. Hand cases have no annotated source-ID endpoint. [Desk one](desk-one.jsonl) · [Desk two](desk-two.jsonl) · [Split implementation](desks.py) · [Reader receipt](reader-freeze.json)

## Reproduction

The bundle runs locally with Python 3.10 or later and the standard library. From this directory, run

```sh
sha256sum -c SHA256SUMS
python3 -B replay.py --verify
```

The replay verifies the sealed gate, original generator, hand rows, gold and reader responses. It checks that each pair has exactly one changed note field and different outcomes, joins blinded tokens back to case IDs, recomputes both probes and all four generated-policy results, and compares the entire serialized score file byte for byte. Reader responses are immutable inputs to this replay. Running without `--verify` prints regenerated scores to standard output. The artifact manifest also covers the scorer and report, written after the gate freeze. [Replay](replay.py) · [Final manifest](SHA256SUMS)
