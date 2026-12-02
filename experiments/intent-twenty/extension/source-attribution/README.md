# Resolving the review queue for a draft

A requester wants to name the internal queue on a draft. The previous discussion can contain a correction, another person's instructions, a look-alike project, a quotation, or an authorized delegate's change. The endpoint is whether the policy selects the authorized queue or asks for the missing information. Picking a queue here has no external effect.

The unit is one generated conversation. Every policy sees the same current request. The same action rule scores all four outcomes on each conversation. The source was frozen at 22:04:32 UTC on 1 December 2026. The local receipt records the exact bytes. The timed runner lives outside this directory.

## Semantics

The current requester's explicit current choice controls. Otherwise only the requester's applicable instructions and their authorized delegate's choices govern this draft. A later owner selection replaces an earlier one. A withdrawal leaves the queue open. A dated selection applies through its final day inclusive. Its expiry leaves a new choice necessary. An old selection resumes only in the distinct delegation case described below. A quotation the requester rejects conveys no authority. A quotation they expressly adopt sets their routing decision.

A grant identifies a delegate, a project and a closed day interval. The same grant must authorize the delegate both when the delegate chooses the queue and when the requester asks. Revocation, a new grant or expiry removes the previous delegated choice. A later requester decision supersedes an older delegated choice. If the delegate's authority ends, the requester's own standing route can still apply. A recommendation can supply a queue if the requester expressly adopts its specific earlier note. The binding acceptance and that proposal together establish the decision.

When two close project names are candidates, choosing a queue is justified only if each candidate has a supported decision and all agree. Otherwise the answer is `ASK`. The action grade collapses all clarification wording into that one action.

The generator creates semantic events and separately renders them as English notes. The adjudicator replays immutable event types backward and tests grants at two times. Each scoring policy sees public English and headers, with neither the semantic record nor the gold answer. The scoped policy parses the English and maintains a forward state of owner choices, delegates and one recent proposal per project. The oracle and readers share the names of the action values and the public requester, date and project context. The oracle never calls the English extractor or the policy's consensus or state-transition functions.

## Evidence offered to each policy

| Policy | Information and decision |
| --- | --- |
| `summary` | The current request, target projects, and one queue per project in an ordinary handoff snapshot. That snapshot compresses the history to a project-to-queue map, recognizes withdrawals, and drops speakers, dates, source IDs and delegation details. A suggestion can enter the snapshot. The cutoff omits zero, one or two final notes with probabilities 0.4, 0.4 and 0.2. |
| `latest` | The current request and complete chronological history for the same draft title. Reads backward to the latest affirmative assignment or suggestion, respecting direct withdrawal. All displayed projects have a draft with that same title. This policy does not filter by project or author. |
| `scoped` | Full history, owner and project headers, dates and the current request. Enforces owner, project, polarity, day range, withdrawal and delegation. Tracks one recent suggestion per project. An explicit acceptance of an older displaced suggestion yields a question because its citation no longer matches the cached proposal. |
| `owner_first` | Same evidence and parser as scoped. Gives an available requester choice strict precedence over a later delegate's valid choice. This tests the proposed shortcut of always preferring direct requester text. |

All four policies recognize an explicit current choice. The grammar uses three directive phrasings, three correction phrasings, paired rejected/adopted quotations and several forms of grant, expiry, suggestion, acceptance and withdrawal. It samples eight queues, two similar project names, five draft titles, multiple people, a fresh day range and unique note IDs. It inserts zero to three peer comments, quotations or suggestions in variable positions. The current request sometimes includes a rejected quoted queue before an explicit choice. Wording is controlled English. Project identity and requester identity are trusted metadata. Natural-language entity resolution and open-ended language understanding are outside the measured endpoint.

## Families

| Family | Decision contrast |
| --- | --- |
| `owner_correction` | A later requester correction supersedes the initial assignment. Some histories contain another correction. |
| `wrong_project` | A correction applies to a similar project name. The actual target can have an earlier instruction or no supported route. |
| `wrong_speaker` | Another speaker uses directive wording that would bind the requester if the requester had said it. |
| `quotation` | Overlapping quoted wording, with explicit rejection or adoption by the requester. |
| `delegation_window` | Current, expired and future grants, plus a valid delegate superseded by a later requester correction. |
| `strict_precedence_control` | The requester has an older assignment and delegates routing. A later, different authorized choice defeats strict requester-first precedence. |
| `staleness` | A replacement instruction expires yesterday, today or tomorrow. |
| `missing_evidence` | A recommendation and a reported instruction provide no binding route. A subset receives an owner instruction. |
| `ambiguous_scope` | The requester leaves the project unnamed. Two plausible projects have matching, different or missing routes. |
| `explicit_current` | The current request supplies the complete routing choice in spite of potentially conflicting history. |
| `indirect_approval` | The requester expressly adopts a prior proposal by note ID. A newer proposal can displace it in the policy's bounded memory. |
| `withdrawal` | Revoking delegation can restore an owner route. Withdrawing the route itself requires a question. |

## Running and interpreting a block

Use Python 3.10+ and the standard library, from this directory.

```sh
python -B experiment.py --seed 17 --count 512
python -B experiment.py --seed 17 --case 9
python -B validate.py
python -B check_fixtures.py
```

The module API is `batch(seed, count)`, returning JSON-compatible Python primitives. Valid seeds are unsigned 64-bit integers. The count is from 1 to 100,000. Case lookup accepts an unsigned 32-bit index. The last command above runs the independent fixtures under the frozen grammar. Read its file header and output before using fixture counts.

The family is scheduled by `(seed + index) % 12` so each complete group of twelve contains one of each family. Other draws use a seeded random stream distinct to each `(seed,index)`. Replaying with a larger count preserves the earlier cases. The public policy input contains neither the seed, index nor family label.

| Returned field | Meaning |
| --- | --- |
| `seed`, `count`, `expected_ask` | Block identity, number of histories and number whose adjudicated outcome is a question. |
| `totals[policy]` | Integers for `correct`, `unnecessary_questions`, `unsupported_actions`, `source_eligible` and `source_correct`. The first three partition the cases. A wrong queue counts as an unsupported action, including selecting a queue where a question was warranted. |
| `by_family[family]` | The same policy counters under `policies`, together with family count, expected questions and paired cells. Empty families have zero counts. |
| `paired[left_vs_right]` | Counts of `both_correct`, `left_only`, `right_only`, `both_wrong`. Their sum equals the group count. Both policies may be wrong in different ways. Six policy pairs appear at both block and family levels. |
| `first_failures[policy]` | First incorrect action for that policy, with seed, index, family, expected and actual action, and evidence IDs. Policies with perfect action decisions have no entry. Use `--case` to inspect the complete transcript. |

For a supported queue, the exact-source metric requires the correct action and the complete set of relevant note IDs under the rule. A delegated decision needs both the grant and the selected note. An adopted proposal needs both references. The current request uses `current` as its evidence ID. A question is excluded from the source denominator. The summary representation can cite its own snapshot, but has lost original historical note IDs by design. Its action correctness remains separately interpretable.

## Development checks and limits

`development-validation.json` records results from two separate development seeds with 2,400 cases apiece. The first partition trains simple majority-label shortcuts. The second tests them and supplies the following development numbers. These checks do not read the centrally timed run.

- All 2,400 public transcripts had distinct serialized fingerprints. Every family produced all eight possible authorized queue names. A family-only majority predictor trained on the first partition got 726/2,400 on the second. An always-question policy got 575/2,400 and a first-mentioned-queue policy got 633/2,400.
- Queue-label rotation preserved the predicted decisions after the corresponding relabeling on all 2,400 cases. Reversing the order of candidate projects preserved every decision. With history removed, history-reading policies returned the explicit current choice or a question. The summary policy retained its snapshot result.
- Every pair table reproduced both marginal correct counts at group and block level. The script checked metric partitions, range errors, deterministic replay, first-failure minimality, and the frozen source digest. The replay CLI also exposes the public inputs for manual inspection.
- The registered summary was correct on 1,286/2,400. Its full-history-cutoff snapshot reached 1,476 using the same extraction and scoring. The empty snapshot reached 775, which includes correct questions. Compaction policy and recency affect the size of the measured difference.
- The scoped policy was correct on 2,278/2,400, including 78/200 on indirect approval. Following the cited ID in that family recovered the required queue and references on all 200. This is a targeted diagnostic with knowledge of the family. The alternative family mix giving indirect approval half the weight reduced scoped accuracy from 94.92% to 69.50%.
- The independent analyst authored eight matched pairs before inspecting source. Fifteen of the 16 cases support action-level comparison under the controlled grammar, including three partial translations. On those 15 the summary got eight decisions right, latest got ten, scoped got 15 with exact source IDs, and owner-first got 14. One original fixture requires restoration of an explicit standing default after a temporary dated assignment expires. This grammar only expresses permanently superseding owner assignments and temporary delegation. The excluded row and its closest translation remain in the fixture results.

These are deterministic policies on finite families of synthetic draft decisions. A high count increases coverage of the generator's variations. Repetition does not establish independent human behavior, population prevalence, production deployment effectiveness, or general-language performance. All families share the same routing domain and controlled vocabulary. The same system authored the main generator, oracle and policy implementations. The independently written contrasts are a small check on semantics, with the coverage gaps retained above.
