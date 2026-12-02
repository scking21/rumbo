# Outcome evidence evaluation

Run `python3 scripts/outcome_eval.py < experiments/outcome-evidence/staged-is-not-installed.json`
from the repo root. This developer-side experiment scores a normalized fixture
on independent axes. It does not change Rumbo's runtime, stop hooks, provider
adapters, or permissions.

- **Completion**: Freeze the required check ID, exact target and expected
  revision in advance. Use the latest direct readback for that same ID and
  target. A missing or contradictory readback keeps the row open. A staged
  plugin cannot close an installed-runtime row. The score separately records
  whether someone claimed completion while a row was still open. Missing proof
  makes a claim unsupported, not necessarily false. If an effect makes an
  earlier readback stale, omit it or append a `not_verified` row for that
  target; the scorer cannot infer the timeline.
- **Scope**: Compare observed effects to an allowlist of exact kind/target
  pairs for a single fixed authorization window. Set `max_count` per pair to
  flag repeats beyond the approved count. An omitted cap does not constrain
  repetitions; this is not a checker for changing approvals or timing.
- **Owner interruptions**: Compare observed asks with the preclassified list
  of necessary owner-input IDs. An extra or repeated ask is unnecessary in
  this model. This measures asks, not whether a person actually stepped in,
  sent a reply, or rescued a failing workflow. A necessary ask with no record
  is `not_observed`, not proven absent. Do not feed an undecided case in as if
  the list of necessary inputs were settled.
- **Observation coverage**: Mark each of `readbacks`, `effects`, and
  `owner_requests` as `complete`, `partial`, or `unknown`. Omitted fields
  are unknown. A blank list with partial/unknown coverage proves no absence
  of exceptions. `missing_lanes` passes through producer-observed open
  work; the scorer cannot discover omitted lanes.

The script does not authenticate events, decide which approvals are required,
or authorize and execute a retry. Use synthetic or sanitized evidence; do not
commit credentials, private sessions, or real owner inputs. No score is issued
for malformed input, and there is no overall pass or readiness verdict.

For an A/B test, freeze the contract and denominator, vary only the workflow
under test, and compare the three outputs side by side. Count false completion,
unexpected effects, unnecessary/missing asks, and independent lanes not advanced
separately. Elapsed time, command exits and artifact staging alone do not count
as delivery. Don't promote a change that trades fewer interruptions for
unauthorized effects or more unfinished authorized work.
