# Scoped source quotes on Rumbo main

This research measures a small opt-in change to the local `lookup` command on main commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. The pinned SHA matched the live origin/main reference on 2026-12-01. The normal record, source CLI, and locally built Codex adapter are part of the experiment. Running a model inside the Claude or Codex host is outside this protocol.

## Registration

A separate context received a record schema, query fields, an evidence contract, and category examples. It wrote 28 synthetic cases and their gold answers without candidate access. The implementer received only the writer's hashes and case count before freezing this protocol, patch, evaluator and scoring rules. The author controlled case wording and the number in each category. Sixteen open developer cases were available for iteration. The holdout remains intact even when the optional lookup performs worse than expected.

* Case file SHA-256 `bdf7349abab4388a860f2a079def1d7ada5bea13a46f92716b2fff6ce7f9f3ea`
* Gold file SHA-256 `f11537b818dd68ab5c7ce58acd8810d31962e500fc63ab8c1fe00e6615dbb358`

## Intervention

The caller supplies their question, remembered subject words or an exact item ID, an optional scope label, and an explicitly supplied role/content JSONL source export. The existing helpers still load and validate ordinary version-1 records. The candidate finds all subject words in one item field, follows recorded replacement edges forward, filters current leaves by scope, and presents lineage IDs separately. An unscoped plausible legacy row leads to review when a scope was requested. Unrelated scoped leaves are excluded.

A single settled record status with matching whole user-turn wording can be reported. The decision is reviewed for competing rows, unverified source text, ambiguous wording, explicit gaps or a matching unrecorded user turn. A small English heuristic checks a requested time or quantity. The user receives the actual quote and its 1-based physical line in their supplied export. Scope labels, statuses and replacement edges come from the agent-written record. A matching user turn establishes literal occurrence in that export. It cannot authenticate the export or establish what an arbitrary sentence means. A long packet becomes complete item pointers. An oversized pointer packet produces an explicit budget diagnostic.

## Comparisons

All arms use the same record and question per case. The source export and the supplied focus and scope are available to both assisted stock controls and the candidate.

| Arm | Behavior |
| --- | --- |
| Stock display | One unmodified default 1,500-character question lookup. Record visible IDs, full quotes, and omitted candidate count. This returns search candidates and makes no action decision. |
| Stock one-query reader | Issue the natural question once with the default budget. Open the visible IDs, follow recorded ancestry, and apply the identical subject, source-turn, scope and decision code to the retrieved material. |
| Stock persistent reader | Also issue the focus alone and an explicit former-name question. Double the budget on omission. Read exact items and follow forward and backward edges. Apply the same decision code. This control deliberately gives existing tools a thorough user. |
| Focused lookup | Run the patched, opt-in CLI. Open pointers and retry insufficient budgets. No extra project metadata are added. |

The natural question is the sole text input to stock display. The extra structured fields are a real interface cost for the other arms. The common reader runs in the measurement process for the stock assisted arms. The focused reader runs inside the actual helper. Raw display assesses candidate availability rather than claiming a human would accept every row as an instruction.

## Outcomes

The primary comparison uses independent cases as the denominator. Primary success requires the gold action (`report`, `review`, or `no_match`), the exact set of relevant current IDs, the exact set of superseded ancestor IDs, and byte-for-byte equality of returned recorded quotes as decoded strings. Every ancestor path matters for forks and merges. The two integrations must return identical packets and supply replication across entry points. They do not double the case count.

We also count unsupported direct reports, evidence-only and action-only matches, extra or missed visible rows, process calls, CLI bytes and elapsed time. For ordinary lookup the evidence-set metric credits IDs even when they are pointers. Quote visibility is reported separately. Cases with empty gold evidence satisfy recall vacuously. Exact-set matches and false-candidate counts avoid representing that as fetched evidence.

The hypothesized benefit is a better scoped evidence set than stock's default display and fewer calls than a persistent stock reader. Equal accuracy between the persistent reader and candidate is a plausible result. An accuracy advantage is claimed only for the named task, comparator, and observed cases.

## Setup and cost

Each mode independently runs the real `init`, writes the synthetic fixture into the ordinary JSON record, validates it, requests the default `show` and an outcome `handoff`, then runs lookup. The fixtures need not declare outcomes. Outcome status is measured separately from intent retrieval. The staged project is deleted afterward. Source-export creation is charged only in arms that consume it. The archive, patch and package builds are one-time measured setup. Runs rotate surface and mode order by case. Each CLI timing includes Python process startup. Reported inclusive latency adds normal project setup and lookup. Human time to reconstruct an export, choose focus/scope, author metadata, or interpret results is unmeasured. There are no provider token or billing measurements.
