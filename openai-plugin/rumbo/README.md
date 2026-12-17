# Rumbo 0.3.43 local plugin review candidate

The package bundles Codex adapter 0.3.43 and Python engine 0.3.22. Run `python3 scripts/commitments.py explain --record PATH --review-roles` to see remaining budget, maximum quantities, sensitive price assignments and schedule margins. The helper reads only the specified record. An optional `check_key` recovers a lost reply on the same worker. After reconnecting, read `rumbo_state` first. Replaying another worker’s matching key on accepted revisions is held without writing evidence. Text checks share one UTF-8 decode per run. The bundled record validator identifies circular replacements before they can hide the current decision. This ZIP is for local review and testing, not public-directory submission. It contains the portable Agent Plugins 1.0 manifest, a stdio MCP server, workflow skills and an inline MCP Apps board. Current public review requires an authenticated public HTTPS MCP endpoint; none is configured or claimed here.

The board lets you preview combinations of open tasks. For the local command line, run `python3 -m rumbo --root PROJECT impact --schedule-template`. Fill in the start date and open tasks’ remaining workdays, then use `impact --schedule PATH`. Independent tasks run in parallel Monday through Friday. Add `--if-accepted TASK` to see how the finish would change if that open task were accepted. The preview leaves the task open.

To limit simultaneous tasks, use `impact --schedule PATH --slots 2`. Read `schedule.capacity` for the proposed assignment and the lower bound. With two slots and independent tasks the planner also tests possible splits of the work within a fixed memory limit. Check `optimal` to see whether the finish is proved earliest. If `deadline_status` is `unresolved`, another assignment might still meet the deadline. Add `--timeline` to see the slot for each task. All tasks use one slot at a time and share the workday calendar.

To keep every remaining task, supply a deadline and add `"minimum_workdays": {"review": 2}` to the schedule if the review could take as few as two workdays. Unlisted tasks keep their estimates. Look in `schedule.compression` for the smallest total reduction. With `--slots`, `schedule.capacity.compression` holds the displayed slot assignments and order fixed. A different order may give a different answer. The timeline shows an example without editing the estimates.

Combine `--slots 2 --deadline-options` to find hypothetical ways to meet a deadline with two slots. Read `schedule.capacity.deadline_options` for the limited plan. Its `choices` list shows up to five examples. A null `minimum_count` means the smallest count is unknown or the deadline is out of reach. `unresolved` leaves feasibility open. An example never accepts a task.

For the unrestricted forecast with a deadline on or after the start, add `--deadline-options` to identify the smallest group of originally open tasks whose hypothetical acceptance would meet it. If that cannot work, the report shows a remaining path and the shortfall. Add `--timeline` to output a self-contained HTML report in place of JSON. Save it to a new private file. It contains project and task information.

For possible changes, add `--review-links` to locate a phrase in a later turn. These search results do not affect warnings. To check for an explicit withdrawal, run `python3 scripts/commitments.py corrections --record PATH --trace` with the original and later user turns as a chronological JSON array on standard input. Compare `pending` with the full wording at the indicated turn numbers. `mentions` can include questions and examples. An empty report cannot confirm permission.

Use `python3 scripts/commitments.py lookup --record PATH --title TEXT` for a complete current or former decision title. Check all returned scopes and follow any `--item` pointers to the full wording.

For a budget with two or more unit prices, `explain --review-pairings` shows the cheapest and most expensive assignments of the same quantities. Compare a sensitive result with the actual quote. Use the option on `handoff` to reopen affected outcomes.

To flag an uncertain price assignment on a required budget check, run `python3 scripts/commitments.py handoff --record PATH --root PROJECT --review-roles`. Inspect any `review` detail against the quote. The preview and handoff leave decisions unchanged.

Python 3.9+ on Linux/macOS is required. The installed launcher starts unbound. The human operator first initializes the approved project through the trusted source-release CLI, then registers an alias using `python3 -m rumbo.registry --plugin-data /absolute/plugin/data add project-alias --root /absolute/project`. The host supplies that same private directory as `PLUGIN_DATA`; aliases live in `projects.json`. The agent calls `rumbo_list_projects`, then `rumbo_connect_project` with only the approved alias. It cannot supply paths or roles or reconnect within that process.

Each installed process gets a unique worker identity. Its task leases last 30–3600 seconds; a restart does not inherit an old process's lease and must wait for expiry before reclaiming. Legacy RUMBO_PROJECT_ROOT, RUMBO_ROLE and RUMBO_ACTOR variables are ignored. The separate trusted CLI remains available for operator-configured workflows.

Installed reviewer workflow is incomplete until a separately authorized reviewer connection is implemented/configured outside this worker-only launcher. This package does not offer reviewer impersonation, lease resumption or human-authority tools. Existing registry schemas are not assumed compatible; unknown configuration fails closed and requires explicit owner review and re-registration.

A root mcp.json client must support the portable ${PLUGIN_ROOT} variable. Actual installation and UI rendering in ChatGPT/Codex remain separate QA gates; protocol and bridge fixtures are not a host certification.

The source release includes test commands, a deterministic synthetic demo, deployment configuration, security/privacy documentation, and a guarded public-package generator. No accounts, tokens or reviewer passwords are included.

## Midnight Blue icon

The local package uses the same folded glass R as the GitHub README. The Codex composer icon and logo both point to the bundled PNG.

## Local commitments

The local package adds `skills/commitments/SKILL.md` and
`scripts/commitments.py`. This explicit workflow provides `init`, `validate`,
`check`, `explain`, `show`, `lookup`, `corrections`, `handoff` and `delivery-gate`, each requiring an authorized `--record` path. It packages
the exact canonical `rumbo/scripts/record.py` bytes at build time as
`scripts/_commitments_record.py`; no independently maintained parser fork is
introduced. Build the local ZIP before running the wrapper; a missing or symlinked bundled runtime fails closed. The wrapper does not search ancestor directories for another runtime.

Use Python 3.9+ and an absolute helper path. `--quote -` accepts exact words on
stdin without shell interpolation. The adapter deliberately exposes no Claude
hooks, private transcript option, automatic stop gate, model call, or additional
MCP permission. Its arithmetic/source checks are not proof of user-message
provenance or complete natural-language understanding. Hosted and Sites packages
exclude this local-only skill and helper. Existing worker/reviewer boundaries
remain unchanged. Local package tests do not verify installation, discovery or
a live session in Codex. Retain the previous reviewed package for rollback; do
not overwrite active installed files or user records during activation.

## Reviewed handoffs

Use the commitments skill to verify a corrected CSV and its saved result. A stream can receive a fresh reviewed record digest and edition receipt for one outcome on each request. The explicit helper verifies a caller-reviewed edition and source cell for cited quantities, reports stale files and preserves bounded work per outcome. An optional physical check compares the saved file with the latest full receipt even when an instruction needs review. A caller can also pin each protected file to its independently observed pre-edit digest. For a large handoff, request a single outcome receipt to return its evidence and the overall decision after every row has been checked. See the commitments skill for the citation fields.

## Guarded questions on local stdio

On an already bound project, call `rumbo_state` with `{"question_task_id":"outline"}` before composing a decision question. Keep the returned `question_observation` from that actual read and pass it as `observation` with `task_id` and `question` to `rumbo_request_decision`. The default guards the whole observed ledger and projected state. Only if all context is known to lie in named tasks, shared terms and their prerequisites, also supply `related_task_ids` with the additional IDs (an explicit empty array declares target only). Unknown context requires the conservative default. A falsely narrow declaration can miss a stale reference. The guard cannot attest to unregistered files or prove anyone read the snapshot.

On `isError:true` and `structuredContent.code == "STALE_QUESTION"`, nothing was appended. The suggested `recovery` is a read on the same bound project; reconsider the wording before any new request. Never discard the guard or just attach a fresh observation to old text. After a lost response, inspect requests before retrying. A question is not a decision or permission. Plain state, old unguarded question calls, receipts and worker-only privileges remain compatible. Use tools/list to detect these optional inputs, not a version guess; if unavailable, guarded behavior is unavailable, not delegated to the old tool. This local protocol test is not an in-host installation or a hosted Sites update.

### Replacing one protected check observation (Codex 0.3.21)
Use ordinary `rumbo_verify_checks` for read-only evidence. If the person explicitly replaces one earlier protected observation for a currently accepted task, call `rumbo_replace_check_observation` with that earlier `observation_id` as `supersede_observation_id` and the same task/contract/artifact revisions. Do not share or substitute the one-use recording token. This local coordination write does not append evidence or change acceptance, and only fences that ID on compatible launchers. Previous-version workers do not participate; do not rely on the fence in a mixed-version workflow. Before using retirement on a project, bring its participating local workers and backup/restore tooling to this version or newer. Old packages cannot reconnect or back up a ledger once any retirement is recorded. Retain a pre-retirement backup if you may need to use the older tooling; do not delete retirement records as a rollback shortcut. After a stale response, read current state rather than retrying the old observation.

### Reviewed decisions and compact handoffs (Codex 0.3.22)
The compact handoff puts runnable and blocked work ahead of completed work. The explicit commitments `corrections` command flags clearly named corrections in authorized user turns provided on stdin. It does not read host session data or change approvals automatically. The interactive local terminal shows the evidence and guards the exact decision basis through confirmation. Source archives include the specific synthetic receipt fixture needed to rebuild the same local Codex ZIP.
