---
name: select-discriminating-check
description: Use when reviewers disagree about an observed product failure, or a team keeps repeating tests that cannot distinguish the remaining explanations.
---

# Select one informative check

Suppose an import preview is empty. Reloading it five more times may confirm the symptom without distinguishing a parser failure from a stale cache. Instead, compare an already permitted local observation whose outcomes differ for those explanations.

1. Recover the currently agreed **project, question and basis**. Write down at least two materially different explanations. For each possible check, record the observable result classes expected under **each** explanation. Include timeouts, inconclusive results and ambiguous outcomes when plausible. Unknown predictions stay unknown; do not manufacture a clean split.
2. Independently recover the current stop state, excluded surfaces, exact eligibility and prior attempts from the approved job. Bind every check to a stable method, surface and input. Renaming a test does not make it new. An inconclusive attempt still counts as an attempt; a proposal that never started does not. Old eligibility does not authorize a changed input.
3. From the optional local plugin root run `python3 scripts/select_check.py plan.json guard.json --review-file observations.json --review-sha256 DIGEST`. See the compact shapes below. The helper reads only the supplied files and does not schedule, contact services, change permissions, issue commands or declare a root cause.

For a proposed matrix, `python3 scripts/select_check.py --map-ids plan.json` only computes identifiers. Have a reviewer compare the predictions with actual independent evidence on the same basis. Record the reviewed identifier and the evidence reference in the guard. Do not mark a map reviewed merely because the helper printed an identifier. An incomplete, speculative, stale or substituted prediction map cannot supply a distinguishing result.

Example plan:

    {"project":"demo","basis":"preview-r2","hypotheses":["parse","cache"],"checks":[{"id":"inspect","method":"read-fixture-stage","surface":"local","input":"fixture-a","cost_units":1,"predictions":{"parse":["empty"],"cache":["populated"]}}]}

Separately recovered guard:

    {"project":"demo","basis":"preview-r2","stopped":false,"excluded_surfaces":["live"],"eligibility":[{"id":"inspect","method":"read-fixture-stage","surface":"local","input":"fixture-a","state":"permitted","reference":"scope-row-3"}],"prediction_reviews":[{"id":"inspect","map_id":"REPLACE_WITH_THE_INDEPENDENTLY_REVIEWED_ID","state":"reviewed","reference":"fixture-observations-3"}],"history":[]}

The placeholder above intentionally yields a hold. Supply observations from the independently retained, current fixture or test report, **not a second copy of the prediction map**. Look up the expected file digest from a separate trusted receipt; computing both the file and pin from an untrusted attachment does not authenticate either. A receipt ID in a footer or the right digest for an irrelevant/stale report does not count. Omitting the observation source leaves the check held.

The observation file has a project and basis that apply to **every record**, e.g.:

    {"version":1,"project":"demo","basis":"preview-r2","records":[{"reference":"fixture-observations-3","check":"inspect","method":"read-fixture-stage","surface":"local","input":"fixture-a","kind":"observed","observations":[{"run":"parse-control-1","hypothesis":"parse","result":"empty"},{"run":"cache-control-1","hypothesis":"cache","result":"populated"}]}]}

There must be a single matching record, with the correct method/surface/input and unique run references, covering the included result classes for every hypothesis. This checks structured **content consistency**, not who collected the data, whether they classified it correctly, or whether a future run can return another class. Inspect the underlying run records when establishing those facts. If origin, interpretation or readiness remains unknown, preserve the hold or report the conditional options; do not request or imply a start. Review records require an exact matrix fingerprint, one current review and an evidence reference; even a matching reference does not authenticate the evidence. The calculation does not infer which explanation caused the incident.

Result-code arrays are sets: reordering them does not require reviewing an unchanged matrix. Codes are otherwise exact: changing a code, route, input or cost changes the identifier. An older order-sensitive identifier still works for its original copy; if only that older receipt exists, recover the reviewed original before translating it. Do not guess equivalent receipts.

A history row has `basis`, `method`, `surface`, `input` and `state` (`observed`, `inconclusive` or `not-started`). The current guard's project/basis must match the plan. Excluded surfaces and stop conditions override proposals. Save actual scope references; fields are not authentication.

4. Exit 0 identifies **one conditional, content-backed option for review**, not a trusted recommendation. It minimizes the maximum number of hypotheses left after any declared result. On a tie, prefer more fully separated pairs and then fewer cost units. Equally scored, equally costly checks that split different groups of hypotheses or use different surfaces remain unchosen tradeoff options. Only equivalent partitions on the same surface use a stable ID as a display tie-break. No probability or wall-time prediction is implied. Check for missing explanations and actual permission, newest existing receipts, meaningful input changes and stop conditions before any action. The helper never authorizes a start.
5. Exit 1 means hold. If useful result classes coexist with a common timeout, `conditional_only` distinguishes that check from a useless reload. These are hypothetical outcomes, not observations: they do not rule out an explanation, select a test, or permit a retry. Missing evidence, exclusions, a stop or an exhausted method do not receive conditional guidance. Read the reason per check; a missing prediction in one row doesn't block a different useful authorized row. Preserve the question if only unpermitted or inconclusive checks remain. Exit 2 means the input is invalid, not that the failure is diagnosed. A real-world outcome outside the proposed classes invalidates the model: record it, revise the explanation set, and do not choose the nearest fit.
