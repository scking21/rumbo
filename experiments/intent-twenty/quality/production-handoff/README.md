# When to reopen the user's wording in a handoff

When a crowded handoff omits recorded wording, give the reader a short cue to open the displayed item with `lookup --item ID`. Rumbo already has that command. The product question is whether a reader uses it to distinguish an unresolved choice from an instruction the user has already given. [Exact lookup on main](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L4641-L4662)

## What #84 measured

Across 45 independently reviewed, meaning-equivalent rewrites in six domains, the candidates went from 42/45 exact decisions to 15/45. They lost 28 previously correct answers and recovered one. The baselines went from 34/45 to 13/45. Six masked model readers given output-format examples matched 45/45 rewrites. Three further rewrites had uncertain equivalence and were scored separately. These are benchmark decisions on constructed inputs. [Cases, counts and reader conditions](https://github.com/scking21/rumbo/blob/24a6fbf49833dbe63958e4a7a41425cbc09b8d4b/experiments/intent-twenty/transfer/README.md#L3-L20)

Two independent proposal boards show why both kinds of error matter.

| Organizer's words and available seats | Correct action | Shortlist repair's answer |
| --- | --- | --- |
| “Anyone tied at the cutoff comes along with them, provided we can seat the whole group.” Two climate proposals tied for one remaining seat. | Ask which of P267 and P591 should take the seat. | Returned only P428, the cheapest proposal. |
| “Earlier filing wins any ties on that list. Of the three, give me just the health IDs.” The user specified the rule for the global impact ranking. | Break the tie by filing order, then report P836. | Asked about P669 and P733. |

The repair got 17/22 boards exactly right, including 2/3 tie questions. Both original policies raised an exception on all 22. Two fresh masked model readers split the boards and returned 22/22 correct, with one response per board. Each approach saw the full public request and table. This comparison did not exercise Rumbo's handoff. [Board 11](https://github.com/scking21/rumbo/blob/24a6fbf49833dbe63958e4a7a41425cbc09b8d4b/experiments/intent-twenty/transfer/topk-followup/predictions.jsonl#L11) · [Board 20](https://github.com/scking21/rumbo/blob/24a6fbf49833dbe63958e4a7a41425cbc09b8d4b/experiments/intent-twenty/transfer/topk-followup/predictions.jsonl#L20) · [Repair counts](https://github.com/scking21/rumbo/blob/24a6fbf49833dbe63958e4a7a41425cbc09b8d4b/experiments/intent-twenty/transfer/topk-followup/README.md#L3-L15) · [Masked readers](https://github.com/scking21/rumbo/blob/24a6fbf49833dbe63958e4a7a41425cbc09b8d4b/experiments/intent-twenty/transfer/native-followup/README.md#L3-L18)

## How the evidence reaches a reader on main

- **Capture.** The local record holds separate item text, a stored quote, status, scope, optional source reference and replacement IDs. A recorder can omit a condition from its summary. Claude's Stop gate compares quotes with a host-supplied transcript. Codex-local relies on accessible conversation evidence supplied to the workflow. Exact lookup returns the stored words. A dispute about their accuracy calls for the original turn when available. [Record fields](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L2107-L2150) · [Claude provenance](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L4985-L5005) · [Codex capture and provenance](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/openai-plugin/rumbo/skills/commitments/SKILL.md#L12-L20)
- **Resume.** Claude calls `show.sh` on a user prompt and after compaction. Codex-local invokes the packaged commitments CLI explicitly. Both use the same renderer. It displays current status, ID, summary and scope first. It adds a whole quote when it fits. In crowded records it rotates through status groups, so even a current row can fall outside the view. [Claude hooks](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/hooks/hooks.json#L3-L34) · [Hook command](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/show.sh#L1-L3) · [Codex runtime packaging](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/scripts/package_release.py#L160-L164) · [Summary selection](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L4434-L4492)
- **Clarification and history.** Claude's pre-write hook also surfaces live items carrying undecided statuses, using their recorded summaries. Question lookup matches words against items and can follow explicit replacement chains when a former name or historical ID is requested. An exact item read returns the complete stored quote, scope, current flag and both directions of direct replacement. An outcome handoff separately carries runnable work, blockers and restart triggers. Its status describes the recorded work inventory. [Undecided items](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L2699-L2729) · [History lookup](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L4529-L4579) · [Exact item](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L4650-L4662) · [Outcome handoff](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L3620-L3644)

## One local run through both adapters

The replay used the two benchmark requests as exact quotes in a **synthetic record**. Its summaries, statuses, one superseded draft and outcome rows were supplied by the fixture. It ran the real Claude `scripts/show.sh` with a synthetic compaction event, and the actual `scripts/commitments.py` from the locally built Codex archive. It invoked neither host UI nor a decision-making model.

| Entry point | Source budget | Complete decision quotes, small record | Complete decision quotes after 26 unrelated preferences | Current decision IDs after crowding |
| --- | ---: | --- | --- | ---: |
| Claude compact hook | 1,500 | Both | Neither | 2/2 |
| Codex `show` default | 1,500 | Both | Neither | 2/2 |
| Codex `show --max-chars 3000` per skill | 3,000 | Both | Health only | 2/2 |

The budgets are **Python string characters**. The wrapper lines and omission markers can extend total output beyond the nominal body budget. The replay separately matches complete JSON-decoded quote lines and displayed status/ID prefixes. On both record sizes, both adapters followed the old ID to the current health item and returned both complete quotes by exact ID. Their outcome handoffs reported `CONTINUE`, with health runnable and climate blocked pending an organizer choice. Record bytes matched before and after. The fixture supplies those statuses. The run measures evidence visibility and retrieval. [Claude default](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/rumbo/scripts/record.py#L5738-L5742) · [Codex default](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/openai-plugin/rumbo/scripts/commitments.py#L19-L25) · [Codex recommended budget](https://github.com/scking21/rumbo/blob/33e4da4068c4a71cf58c879240cd188bbf48e7ea/openai-plugin/rumbo/skills/commitments/SKILL.md#L24-L30) · [Recorded output](smoke.json)

## Test before rollout

Compare today's omission marker with a same-budget view that names the existing exact-item command when a visible row has lost its quote. Use fresh synthetic boards and opposite-decision pairs with the same table. Change only whether the organizer supplied a tiebreaker, retain cases with superseded instructions, and include independent work that can proceed. Give blinded readers the same table, entry point, total character allowance and lookup access. Record exact action **and IDs**, acting on a genuinely open choice, asking again after an explicit instruction, completed independent work, lookup calls, read characters and elapsed time. Report paired wins and losses separately for each adapter and budget. Advance only if exact decisions improve on the holdout without increasing either clarification error or suppressing independent work. This is a candidate test. The observed visibility gap alone cannot establish a wrong product decision.

## Replay

The replay ran with CPython 3.12. Use a clean checkout of main commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. A GitHub branch lookup and `git ls-remote` independently returned this SHA on December 1, 2026. The tested #84 snapshot is `24a6fbf49833dbe63958e4a7a41425cbc09b8d4b`. The script creates a temporary project and a local ZIP, verifies the packaged runtime bytes, runs both helpers, and removes the temporary files. The replay needs no account or network access once the pinned checkout is present.

```sh
python3 -B smoke.py --repo /path/to/pinned/rumbo --work-dir . > observed.json
diff -u smoke.json observed.json
```
