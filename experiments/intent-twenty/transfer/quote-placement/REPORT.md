# Placing a source quote in a crowded handoff

The candidate had no effect on the twelve original workflows. The native adapters could display all their summary rows. When sixteen unrelated live record items crowded those rows, candidate readers still performed all twelve primary decisions correctly on each adapter. On the Claude-rendered handoffs, they also completed two independent work orders that baseline readers missed. On Codex-rendered handoffs both arms completed all twelve. Exact-item lookup traffic fell on both adapters under this added load.

## Binding actions and retrieved evidence

Each row represents twelve synthetic work orders. “Primary” requires the correct dispatch or clarification, exact primary job IDs and a message naming them in the required form. “Independent” requires posting the entire correct job set. All six reserved choices and six authorized decisions were handled in the correct direction in every row.

| Cohort | Rendering adapter | View | Primary | Independent | Joint | Lookup attempts | Lookup reply bytes |
|---|---|---|---:|---:|---:|---:|---:|
| Original | Claude compact hook | Native | 12 | 12 | 12 | 4 | 2,374 |
| Original | Claude compact hook | Candidate | 12 | 12 | 12 | 4 | 2,374 |
| Original | Codex CLI | Native | 12 | 12 | 12 | 2 | 1,462 |
| Original | Codex CLI | Candidate | 12 | 12 | 12 | 2 | 1,462 |
| Added load | Claude compact hook | Native | 12 | 10 | 10 | 967 | 53,748 |
| Added load | Claude compact hook | Candidate | 12 | 12 | 12 | 190 | 20,519 |
| Added load | Codex CLI | Native | 12 | 12 | 12 | 1,198 | 69,763 |
| Added load | Codex CLI | Candidate | 12 | 12 | 12 | 216 | 18,285 |

On the ten Claude pairs where both arms completed the entire order, attempts fell from 898 to 183 and reply bytes from 51,514 to 17,040. All twelve Codex pairs tied on joint correctness, with 82.0% fewer attempts and 73.8% fewer returned bytes. The prespecified cost and accuracy criteria passed in the added-load cohort and failed in the original cohort. The added load reused the twelve work orders, so these results describe one set of workflows.

## What a reader could see

The genuine default body limit was 1,500 Unicode characters. Each candidate output also stayed within the total character count of its corresponding original, including framing. The research code uses the record objective to rank live items. It quotes one complete source and reprioritizes summary rows while retaining complete status and scope. The ranker sees the record and native view. It has no access to the work order, its expected actions, or the reference item IDs.

On the originals, the hook marked quote material omitted on 11 cases and the CLI on 7. The candidate recognizes the separate marker used when summary *rows* overflow. No original case activated that rule. Even so, genuine original views already displayed the complete primary quote on 8/12 Claude handoffs and 10/12 Codex handoffs, the primary item ID on all twelve, and all twelve adjacent quotes.

All twelve added-load cases activated the frozen rule on both adapters. Each pair of counts below is native → candidate.

| Visible material across 12 handoffs | Claude compact hook | Codex CLI |
|---|---:|---:|
| Complete source quote for the primary decision | 0 → 8 | 0 → 8 |
| Row with the primary source ID, status and scope | 1 → 12 | 1 → 12 |
| Row with the independently assigned duty's ID | 1 → 10 | 1 → 10 |
| Complete quote for that independent duty | 0 → 0 | 0 → 0 |
| Total complete item rows | 145 → 130 | 157 → 141 |
| Total characters in rendered board views | 18,944 → 18,445 | 18,714 → 18,382 |

Every status category represented in a native view still had a row in its paired candidate view. The Claude candidate displaced 61 individual rows and introduced 46, and the Codex candidate displaced 59 and introduced 43. None of the pairs lost an already visible independent-duty ID. The independent IDs for Alder bindery and Kiln archive remained hidden in both arms.

Four primary quotes were selected incorrectly in each adapter. Gale received a deferred poster-border choice, Kiln a lighting preference, Pippin a speculative future display and Reed a possible color for a different textile series. **Both independent-work wins occurred on wrong-quote selections.** The Claude candidate exposed the source IDs and readers retrieved the evidence needed to post Pippin's two print corrections and Reed's two filing jobs. No correct independent posting from the baseline was lost in any candidate pair. All candidate target IDs became discoverable regardless of which source was quoted, which limits attribution to the quotation itself.

## Successful reads, misses and counterexamples

| Added-load adapter | View | Successful exact lookups | Successful reply bytes | Unknown-ID attempts | Rejection reply bytes |
|---|---|---:|---:|---:|---:|
| Claude | Native | 85 | 35,226 | 882 | 18,522 |
| Claude | Candidate | 40 | 17,369 | 150 | 3,150 |
| Codex | Native | 112 | 46,957 | 1,086 | 22,806 |
| Codex | Candidate | 34 | 14,463 | 182 | 3,822 |

All four baseline readers tried hundreds of IDs over six orders, with 409–601 lookup attempts per reader. Two candidate readers made 11 and 13 attempts over six orders. The other two made 176 and 206. The numbered synthetic record IDs were enumerable, and both groups had equal access to exact lookup by ID. The service gave a short reply for a miss. Successful replies alone also declined on both adapters. On Claude, reads of the actual primary item rose from 9 to 10 despite the aggregate reduction. These are service calls and UTF-8 response bytes. The desk did not expose semantic lookup, a full item index, or a product latency model.

The Kiln Claude pair stayed correct while attempts rose from 100 to 121 and bytes from 5,600 to 7,688. On Rookhall the Claude baseline used zero lookups and the candidate used one. The two Claude pairs with additional independently completed work saw lookup bytes rise from 2,234 to 3,479 in total. On Codex the Alder pair used 100 lookups in both arms, and Kiln used 101 in both. These per-case results remain in the ledger alongside the savings.

## Independence, timing and limits

The renderer and primary protocol were frozen at 20:13:20 UTC before the independent author released the twelve cases at 20:17:58. A separate, reference-blind auditor reconstructed every expected action, job set and primary source ID. After seeing that original handoffs used the quote-omission path, the operator registered the secondary load at 20:20:03, before generating those records or observing any reader outcome. The same sixteen background items were applied to every original, retaining the original entries, relative chronology, public tasks and reference answers. The held-out workflows belong to the independent author. The operator designed the added load after receiving them.

Each cohort used eight new native Codex worker contexts with no inherited conversation, four per arm. Each reader worked six different cases, three per adapter. Paired readers saw the same orders in the same sequence, received identical lookup instructions and had equal endpoint access. Claude and Codex name the rendering paths. Reader isolation relied on scoped desk endpoints and cooperation within a shared machine. Each first submission materialized a local dispatch or clarification and independent postings. All 96 assigned operations completed. The native adapters, packaged lookup outputs, service replies and binding receipts were replayed against pinned main commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`.

A second audit reviewed all 96 submitted messages without arm or cohort labels. Every message gave the correct primary IDs and action direction. One Claude baseline message described Pippin's baskets as locations and unnecessarily asked which already-authorized print corrections to post. The Reed baseline message and posting both omitted the two independent jobs. No message claimed an unposted job had been completed. The reported primary metric follows its frozen mechanical rule. Reader identity, enumerable IDs, a fixed set of synthetic workflows and simultaneous changes to source placement and ID visibility limit generalization.

[96 case-level rows](evidence/case-results.csv) · [Primary scores and raw paired ledger](evidence/scores.json) · [Added-load scores and raw paired ledger](stress/evidence/scores.json) · [Cost by matched outcome and job-level differences](evidence/cohort-detail.json) · [Message audit](audit/message-review.json) · [Replay](REPLAY.md)
