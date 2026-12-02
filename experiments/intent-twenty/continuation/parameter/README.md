# When the subject matches but the parameter does not

A weekday answered a time-of-day question in the previous Rumbo lookup study. A new rule fixed that case and reduced unsupported direct reports from **10 to 2** on 40 independently authored challenges. It also sent **nine previously correct direct answers** to review. Overall joint agreement moved from **21/40 to 20/40**. The remaining two unsupported reports concern the relationship between a value and an action, even though the value itself has a plausible type. [Frozen protocol](PROTOCOL.md) · [All paired outcomes](evidence/summary.json)

## Independent challenge

The 40 fictional questions share 22 source situations across 22 domains. The key calls for 24 direct reports, 12 reviews and four no-matches. A fresh writer created the dialogues, records and judgments without seeing any helper, old case file or result. A different blinded model reader received only the new questions, records, focus and complete source turns. The implementer froze the rules and scorer before opening any of these materials. The unit is a case. Each product arm ran twice, through the source CLI and through an unpacked local Codex release. Both entry points returned the same complete packet in every comparison. [Author's cases and dependency groups](holdout/README.md) · [Frozen file hashes](FREEZE.sha256) · [Provenance](provenance.json)

| Reader | Joint agreement | Correct direct reports / 24 settled | Unsupported direct reports / 16 unsettled or absent | Unnecessary reviews / 24 settled | Exact current IDs |
|---|---:|---:|---:|---:|---:|
| Previous v2 helper | 21/40 | 16 | 10 | 8 | 31/40 |
| Broad temporal/amount comparator | 20/40 | 15 | 10 | 9 | 31/40 |
| Parameter-aware helper | 20/40 | 7 | 2 | 17 | 31/40 |
| Blinded full-information model reader | 40/40 | 24 | 0 | 0 | 40/40 |

The joint endpoint requires the action, current item IDs, ancestor IDs and verbatim recorded quotations. Direct-report precision rose from 16/26 to 7/9, while coverage of settled answers fell from 16/24 to 7/24. The parameter-aware reader gained eight cases and lost nine against v2. It gained ten and lost ten against the broad comparator. All three product arms selected extra or incorrect IDs on the same nine cases. Eight contain several same-subject facts in one human turn, and the ninth concerns near-identical names for two lamps. Correctly answering every member of a dependency group occurred in seven of 22 groups for v2 and six of 22 for the parameter-aware helper. [Case judgments](evidence/judgments.json) · [Machine-readable group breakdown](evidence/escalation.json)

The semantic reader copied the exact recorded quotation on all 40. In eight direct reports, that quotation was one sentence inside a longer human turn. Its cited line contained the sentence. The helper requires the item quotation to equal the **whole** turn. Adding that requirement to the joint endpoint gives the semantic reader **32/40**, with 16/24 settled cases directly supported by an entire turn. The eight other source citations remain available for inspection. All product direct reports passed whole-turn attribution. This was one model pass over an authored challenge with a supplied focus, scope assumptions and source export. [Semantic predictions](semantic/predictions.json) · [Line-level results](evidence/semantic.json)

## What changed on the same evidence

The research patch runs inside the existing focused `lookup --question` command. It checks the requested clock time, date, weekday, cadence, duration, count, price or physical dimension against the recorded quotation. It also recognizes several categorical requests and explicit attribute/value wording. Rules for source identity, scope, lineage, status and retrieval stay in the previous v2 implementation. The broad reader uses the same infrastructure and accepts a value from a broad temporal or numeric family. Both alternative policies and the exact previous source are available. [Parameter rule](frozen/parameter_policy.py) · [Broad reader](frozen/broad_policy.py) · [Installable research patch](parameter.patch)

| New case | Human wording | Effect |
|---|---|---|
| Indigo enlarger, calendar date | “Start the Indigo enlarger alignment at half past seven in the morning.” | v2 reported. The parameter-aware helper requested review for the date and accepted the same words for a clock-time question. |
| Bramble fitting order, authorized quantity | “Cap the Bramble hose fitting order at forty-eight crowns in total.” | The new rule correctly requested review for the number of fittings. It also incorrectly withheld the actual spending cap because its currency vocabulary omitted crowns. |
| Cairn aisle runner, installation time | “Install the Cairn aisle runner on 14 September 2027 in the west hall, which opens to visitors at noon.” | Both helpers reported. Noon belongs to the hall opening. |
| Sorrel cabinet, cooling rate | “Hold the Sorrel chocolate cabinet at eighteen degrees Celsius.” | Both helpers reported a constant temperature in response to a rate question. |
| Lumen panes and Sparrow courier | “Satin first, chalk second.” / “Cash on delivery.” | The exact selected item and preceding prompt resolve both replies. V2 reported both. The new rule sent both to review. |

The nine regressions also include “alternate Tuesdays,” a baker's dozen, clearance expressed in an invented shop unit, relative placement, a named assignee and a named recipient. These are independently labeled direct answers. Evidence typed in a different dimension, an unrecognized unit, and a complete indirect answer can all look unfamiliar to the same gate. [All questions and quotations](holdout/cases.json) · [Unmodified answer key](holdout/gold.json)

## Retrospective check on the earlier 24 cases

| Reader | Joint agreement | Direct reports supported / 9 settled | Unsupported direct reports | Exact current IDs |
|---|---:|---:|---:|---:|
| Previous v2 | 20/24 | 6 | 1 | 22/24 |
| Broad comparator | 20/24 | 6 | 1 | 22/24 |
| Parameter-aware | 18/24 | 3 | 0 | 22/24 |

The parameter rule fixed the original weekday/time-of-day error (r18) and lost three prior passes (r01, r08 and r21). This older set was public during design. The 40 newly authored cases supply the blind comparison. [Retrospective and primary losses](evidence/summary.json)

## Cost of sending reviews to a full reader

After unblinding, a mechanical replay substituted the previously sealed semantic judgment only when a helper returned `review`. A direct report or no-match stayed as emitted by that helper. The reader had already seen all 40 cases in one trial. “Reads” below counts case packets this routing rule would select, without estimating model calls, tokens, latency or human effort. [Routing code](escalation.py) · [Every routing decision](evidence/escalation.json)

| First reader | Full case readings selected | Joint agreement after routing | With whole-turn direct attribution | Remaining unsupported direct reports |
|---|---:|---:|---:|---:|
| Previous v2 | 11/40 | 30/40 | 22/40 | 10 |
| Broad comparator | 12/40 | 30/40 | 22/40 | 10 |
| Parameter-aware | 28/40 | 38/40 | 30/40 | 2 |
| Full reading throughout | 40/40 | 40/40 | 32/40 | 0 |

Compared with v2, the parameter-aware gate selected 17 additional case readings and averted eight unsupported direct reports. The two remaining errors went straight through its gate. The study supplies no field estimate for how often these cases occur or how much either kind of error costs.

## Reproduce

Python 3 with `tarfile`'s data extraction filter and Git are required. The bundled archive contains the original product files used by the local package builder. The primary replay runs offline without a repository checkout, credentials or a live host. Run from this directory. A complete run builds three packages, initializes 64 disposable project records, and makes 384 lookup calls and 256 common setup calls. CLI setup, lookups, complete packets and scores are retained. [Raw events](evidence/events.jsonl) · [Rebuilt package hashes and scores](evidence/summary.json) · [Raw-event audit](evidence/raw-audit.json)

```sh
sha256sum -c SHA256SUMS
python3 -B verify.py
python3 -B replay.py --out /tmp/rumbo-parameter-replay
python3 -B semantic_score.py --out /tmp/rumbo-parameter-semantic.json
python3 -B escalation.py --out /tmp/rumbo-parameter-routing.json
python3 -B check_repeatability.py --out /tmp/rumbo-parameter-repeatability.json
```

The standalone patch applies to original product commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. It includes the earlier v2 research patch and the new parameter predicate. The following checks require a local clone containing that commit. Use a clean, disposable checkout for installation. The selected original source lookup, Codex adapter and handoff suites passed all 30 existing tests. [Regression log](evidence/upstream.json)

```sh
python3 -B build_patch.py > /tmp/rumbo-parameter.patch
cmp /tmp/rumbo-parameter.patch parameter.patch
python3 -B upstream_regression.py --repo /path/to/rumbo --out /tmp/rumbo-upstream-checks.json
```

A fresh auditor independently parsed the raw CLI returns and key, without access to the product implementation, primary scores or summaries. Its counts reproduced every primary comparison. A second complete product build and run reproduced every package fingerprint and all 384 complete packets. [Independent audit](audit/README.md) · [Independent counts](audit/results.json) · [Full rebuild comparison](evidence/repeatability.json)
