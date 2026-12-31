<h1>
  <img src="openai-plugin/rumbo/assets/icon-midnight-blue.png" alt="" width="64" height="64"> Rumbo
</h1>

Know what your coding agents changed, what evidence supports it, and what still needs your decision.

Rumbo is a local-first contract and evidence ledger for agent-assisted software work. You agree on a goal and bounded tasks; agents claim work, register exact artifact bytes and add evidence; the human owner accepts or rejects the result. Changing requirements, artifact bytes or dependency decisions makes earlier acceptance stale.

Use it when multiple workers hand off work, you need to preserve agreed constraints, or “the checks passed” is not enough to decide whether a result is ready. Rumbo records the agreement and evidence; it does not supervise models or guarantee correctness.

*Rumbo* is Spanish for a ship's course or heading.

## Start here

- **See the board:** run [the local synthetic demo](#try-the-deterministic-demo) below
- **Try the full workflow:** follow [the copy-paste local quickstart](docs/QUICKSTART.md), from contract to human acceptance
- **Connect an agent:** use [the installed local plugin setup](docs/INSTALLED-PLUGIN.md) after initializing an owner-approved project
- **Use it in the cloud:** [set up Rumbo](docs/CLOUD.md) for Codex Cloud, dots, Duet or Claude cloud sessions, and carry a decision record between computers
- **Recover a decision after a handoff.** [Look up a current or former title](docs/TITLE-LOOKUP.md), search by wording or open the exact item by ID. [Check for a later change of plan](docs/CORRECTIONS.md) before acting on it.

Local file registration works on files in an explicitly selected project root and detects later changes there. Remote/hosted workflows use server-mapped files or explicitly uploaded bytes; they cannot see your laptop or detect later edits to the original uploaded file. The [experimental Sites runtime](openai-sites/README.md) has an owner-private deployment; managed authentication and reviewer access remain unverified.

## Requirements

Python 3.9+ on POSIX (Linux/macOS) is required; tested on Linux/Python 3.12. The core and server use the standard library. Windows is not supported by the current symlink-safe file-opening implementation. The optional OAuth owner portal requires Python 3.10+ and Authlib/Requests; the optional WorkOS profile also requires PyJWT/cryptography; it was tested on Python 3.12. Development-only schema and browser checks use optional tooling.

No installation or third-party Python packages are needed for the demo and local quickstart when run from this repository root. Obtain the source checkout first, then keep your terminal in the directory containing this README and `rumbo/`.

## Try the deterministic demo

From this repository root, paste the following into a POSIX shell. Each run creates a fresh temporary project and lets the OS choose an available port:

```sh
demo_root="$(mktemp -d "${TMPDIR:-/tmp}/rumbo-demo.XXXXXX")"
python3 -m rumbo --root "$demo_root" demo
python3 - "$demo_root" <<'PYCONFIG' > "$demo_root/server.json"
import json, sys
print(json.dumps({"mode": "demo", "demo_root": sys.argv[1]}))
PYCONFIG
python3 -m rumbo serve --config "$demo_root/server.json" --port 0
```

The server prints `Rumbo HTTP listening on 127.0.0.1:PORT`. Open `http://127.0.0.1:PORT` on the same computer, substituting the printed port; press Ctrl-C in the terminal to stop it. To choose a fixed port instead, replace `--port 0` with an available port such as `--port 8765`.

The data is visibly synthetic. It includes accepted export work, a failed dependency-baseline check, a reviewer assertion awaiting a human, a stale document and blocked/unclaimed work. Demo mode provides no writable MCP access and refuses to expose a project if its current `demo` flag is false. No model calls, accounts, passwords or telemetry are needed. The temporary project remains available for inspection in `$demo_root`.

## Find what is holding up a project

On the board select **Blocking work · by impact**. Open a prerequisite to see the tasks waiting on it, or open a blocked task to find where to start. A task waiting on two independent prerequisites gives each half a point. Multiple paths through the same prerequisite count once.

Run `python3 -m rumbo --root "$demo_root" impact` in a second terminal with the demo directory set, or substitute your own project directory. [How impact is calculated](docs/BOARD.md#follow-blocked-work)

To see what could start next, open **Preview dependency changes**. Select the dependency check alone, then add the review. The release can start only when both prerequisites are accepted. Try the [read-only CLI example](docs/IMPACT.md) to compare those two scenarios.

To compare dates, start with `impact --schedule-template`, fill in the open tasks’ remaining workdays and run `impact --schedule PATH`. The [forecast example](docs/SCHEDULE.md) shows how two plans with the same number of rounds can finish on different days. Add `--deadline-options` to see which open tasks would have to be accepted to meet a deadline. Add `--timeline` for an [offline report](docs/SCHEDULE.md#open-an-offline-timeline) of the current plan. Include `--if-accepted TASK` to compare it with a hypothetical preview.

To [keep every remaining task](docs/COMPRESSION.md), include a deadline and `minimum_workdays` for the tasks you could shorten. See how much time you would need to save and one way to reach that target.

If only two tasks can run at a time, add `--slots 2`. Combine it with `--deadline-options` to see which [sets of decisions](docs/CAPACITY.md#compare-deadline-options) could change a late finish. See [how the two-slot calculation works](docs/CAPACITY.md#two-slots-with-independent-tasks) and check whether the proposed finish is proved earliest.

For a budget or schedule, [explain a decision record](docs/PLANNING-MATH.md) to see the remaining time, maximum quantity at a given price, or whether reversing an uncertain price and limit changes the answer. Use [quantity review](docs/PLANNING-MATH.md#check-which-quantity-goes-with-each-price) when each price has its own headcount.

## Use a real project

Start with [the complete local quickstart](docs/QUICKSTART.md). It creates a disposable project, supplies the exact contract and artifact used by every command, and shows the owner-confirmed acceptance step. Then adapt [the contract guide](docs/CONTRACTS.md) to the real request and use the actual task IDs and current revisions from `state`.

Add `.rumbo/` to the project's `.gitignore`: its private state contains the original request and review text. The human owner initializes the contract through the trusted local operator flow. Its typed confirmation is an accidental-use safeguard, **not proof of human identity**; agents must never impersonate the owner. Use host policy and operating-system separation where that matters.

Agents can use the explicit local CLI shown in the quickstart or [the installed MCP plugin](docs/INSTALLED-PLUGIN.md). A remote MCP server can register files already in its mapped root, or receive explicitly authorized UTF-8 text with `rumbo_ingest_artifact` (128 KiB per file, 64 MiB total per project). `rumbo_read_artifact` lets reviewers inspect exact registered bytes. Upload receipts establish received-byte identity only, not a Git commit, repository provenance or test execution. There is no automatic repository sync. See [deployment](docs/DEPLOYMENT.md).

## Components and release status

| Component | Version | What's new |
| --- | --- | --- |
| Python engine | **0.3.22** | [Preserve approval after a lost check reply](docs/CHECK-RECOVERY.md) when a worker reconnects. |
| Local Codex plugin | **0.3.43** | [Bind current checks to the reviewed record and keep limits on restart](docs/DELIVERY-SURFACE.md#current-direct-checks). |
| Claude Code plugin | **0.3.114** | [Corrections that last](docs/UPDATE-2026-12-31-corrections-that-last.md): a correction of style in one session is followed in the next. [One change, every file](docs/UPDATE-2026-12-31-one-change-every-file.md): a changed fact replaces the old one in the record, and the files that still have it are named. [Where were we](docs/UPDATE-2026-12-31-where-were-we.md): a new session knows what you reported as done, and no longer reopens yesterday's orders. [Rumbo says it once](docs/UPDATE-2026-12-30-say-it-once.md): after the first message only new, changed and relevant decisions are shown again, less than half the text per message. [Short sessions leave something behind](docs/UPDATE-2026-12-30-short-sessions.md): a rule in your first message is put to the agent at once, so a session of one or two messages also leaves a record. [The agent looks back when Rumbo hears nothing](docs/UPDATE-2026-12-29-look-back.md): at the fourth message without a record the agent looks back over what you settled, and rules given one per line become decisions. [A plan in steps outlasts the session](docs/UPDATE-2026-12-29-plans-in-steps.md): a plan told in steps is kept for the next session, and a step you take out stays out. [A rule used as the goal's words is not lost](docs/UPDATE-2026-12-29-rule-used-as-goal.md): a rule that the agent quotes for the goal is still offered as a decision. [A session starts with the whole record](docs/UPDATE-2026-12-29-whole-record-first.md): the first message of a session, and the first after a compaction, brings every decision and not only the newest. [A coding session gets a record too](docs/UPDATE-2026-12-29-coding-sessions-start.md): the third decision in a session suggests starting a record, also without planning words. [Subagents know what you decided](docs/UPDATE-2026-12-29-subagents-know.md): a subagent starts with what you ruled out, decided and left open. [A decision changed in another session is pointed out](docs/UPDATE-2026-12-29-changed-elsewhere.md): a decision changed in another open session is named at your next message, with what it was. ["Do the audit first, then the write up" is kept](docs/UPDATE-2026-12-29-orders-and-ways-back.md): orders for the work, ways back and "I'd go with the second title" are proposed for the record. ["No Redis" can stop an import of Redis](docs/UPDATE-2026-12-29-ruled-out-tools.md): a tool you rule out by name can be held back from files and commands. [Requirements in everyday words](docs/UPDATE-2026-12-29-requirements.md): "ask me before you publish" and "the summary must fit on one page" are offered for the record too. [When you change your mind, the old decision goes](docs/UPDATE-2026-12-29-changed-minds.md): "let's use Redis after all" now names the decision it undoes, also one you had ruled out or put off. [Only your own words count as your decisions](docs/UPDATE-2026-12-29-whose-words.md): a forwarded mail, a reviewer's comment or an app notice is no longer offered as something you decided. [Decisions said as plain statements](docs/UPDATE-2026-12-29-plain-statements.md): "Mapbox is out" and "Two decimals everywhere" are offered for the record too. [A wording rule holds in the answers too](docs/UPDATE-2026-12-29-ruled-out-in-answers.md): when an answer uses text you ruled out, such as an em dash, the agent is told at your next message. [A decision left unrecorded reaches the next session](docs/UPDATE-2026-12-29-left-over-decisions.md): what one session proposed and never recorded is shown once to the next, with the day you said it. [What you put off comes back on its day](docs/UPDATE-2026-12-29-due-days.md): "hold off until Monday" keeps its day, and the agent is told when it comes; deadlines too. [The Verify run is faster](docs/UPDATE-2026-12-29-faster-verify.md): the adapter tests run side by side, on GitHub and on your computer with `python3 scripts/run_adapter_tests.py`. [Files written from the shell are checked too](docs/UPDATE-2026-12-29-shell-writes.md): a plan written with `cat > plan.md` in Bash gets the look a Write gets, and what you type meanwhile shows at the next command. [Short answers keep their questions](docs/UPDATE-2026-12-29-numbered-answers.md): "1 postgres, 2 yes" gives two decisions with their questions, and a pick such as "2" says what was picked. [Banned text is caught before it lands](docs/UPDATE-2026-12-29-ruled-out-text.md): a commit, command or file with text the user ruled out is held once before it goes through. [What you type while the agent works is caught](docs/UPDATE-2026-12-29-typed-while-working.md): decisions typed in the middle of a turn are proposed at the next file write or prompt. [The first message's rules reach the record](docs/UPDATE-2026-12-29-rules-first-message.md): a brief that lists rules asks for a record, and starting one lists what was already decided. [The rules in a brief are kept](docs/UPDATE-2026-12-29-brief-rules.md): a message with a list of rules now has each rule proposed (3 of 23 labelled rule lines before, 23 of 23 after), one command records them all in your words, and a bullet that starts with "Don't" no longer makes the bullet under it fail the Stop gate. [Short decisions are proposed, goodbyes are not](docs/UPDATE-2026-12-29-short-decisions.md): "No Redis", "Postgres it is" and "Slip 2.4.0 to the 22nd" now reach the agent as decisions to record (24 of 75 labelled short decisions before, 64 after), and "let's leave it there for tonight" no longer does. [The hooks start faster](docs/UPDATE-2026-12-27-hook-start.md): with a record, the prompt hook takes about a third less time (80 ms to 53 ms typical here), and the Stop and write hooks about a quarter less. [GitHub builds the upload file](docs/UPDATE-2026-12-25-upload-file.md) for a claude.ai account after each passing check, and a computer that runs an older copy than the one that saved its record says so. [The record follows the project between cloud computers](docs/UPDATE-2026-12-24-keep.md): each Stop saves it to a folder that outlives the computer, and the next session gets it back. [A reworded item is named, not called unsaid](docs/UPDATE-2026-12-24-reworded-and-evals.md), and three eval cases that show what the record carries across sessions. [Fewer false Stop blocks](docs/UPDATE-2026-12-24-live-test-fixes.md), found by running 0.3.80 in live sessions. [Faster and tested](docs/UPDATE-2026-12-23-performance.md): the Stop hook checks a long session in under 2 seconds and blocks at 7 seconds instead of being cut off at 10, record writes are 2 to 3.6 times faster, the planner proves more plans best, lookups rank better, and forecasts can show a likely date, a safe date and the chance of meeting a deadline. [Rumbo on cloud computers](docs/CLOUD.md): the plugin and its hooks in Claude cloud sessions ([tested there](docs/UPDATE-2026-12-23-brief-words.md)), a skill that needs no hooks for Codex Cloud, dots and Duet, and `carry` and `resume` to move a record between computers. Schedules, [budgets and time windows](docs/UPDATE-2026-12-22-value-ranges.md) take ranges such as "3 to 5 days" and are judged on the worst case, and a crowded summary [leads with what the prompt is about](docs/UPDATE-2026-12-22-prompt-summary.md). Keeps 0.3.72's [activity log](docs/UPDATE-2026-12-17-activity-log.md) and 0.3.71's [schedule check](docs/UPDATE-2026-12-17-finishes-by.md). |

[Retry a check safely](docs/CHECK-RECOVERY.md) · [Review a handoff](docs/REVIEWED-HANDOFFS.md) · [Understand the ask audit](docs/UPDATE-2026-12-05-ask-audit.md)

[Optional mutation receipt experiment](docs/MUTATION-RECEIPTS-v1.md) · [Earlier release notes and experiments](docs/RELEASE-HISTORY.md)

The separate [OpenAI Sites runtime](openai-sites/README.md) has an **owner-private deployment**. It is an experimental hosted upload workflow, not the Python executable engine; managed authentication and reviewer access remain unverified. No public-directory upload, submission, approval or publication is claimed. The local Python plugin remains a separate reviewable distribution.

A Sites review-draft ZIP can be prepared before portal verification, with unresolved fields omitted and a separate honest readiness report. Final submission still needs verified access, required review materials and owner review. See [draft packaging and submission sequence](docs/DRAFT-PACKAGING.md); historical local-only verification is in [the earlier release report](docs/RELEASE-REVIEW.md).

The goal remains a free public plugin in the OpenAI ecosystem, using the existing Sites candidate or another supported OpenAI route without additional-cost services or an external-hosting fallback. No new dashboard work is planned. A synthetic local-engine walkthrough and approved policy review copy are published in the OpenAI-hosted review materials. Independent security-audit approval is not a mandatory submission gate; existing test coverage and its limits remain documented. See [current scope and milestones](docs/SUBMISSION-REQUIREMENTS.md#current-scope-and-milestones).

### What works

- Versioned human-owned contracts with original words, constraints, bounded tasks and dependency checks
- Expiring task claims with transactional conflict detection
- SHA-256 artifact identity confined to an explicitly selected project root, plus bounded authorized UTF-8 artifact uploads and exact-byte review
- Deterministic `file_contains`, `json_equals` and `sha256` checks; attributed `manual_review` assertions
- Evidence and decisions bound to exact contract/artifact revisions; changed bytes, requirements and dependency decisions invalidate acceptance
- Human acceptance distinct from work claims, passing checks and reviewer assertions
- SQLite persistence with a hash-linked event chain and restart verification
- Agent-safe CLI, MCP stdio and authenticated stateless Streamable HTTP; no human approval tools in MCP
- A separate OAuth/PKCE browser owner portal for mapped accounts to create/revise contracts, inspect exact bytes and decide, with secure sessions and CSRF protections
- An inline MCP Apps acceptance board plus an anonymous **synthetic-only** local demo
- Operator-only SQLite-consistent backup/restore with historical-upload verification
- Optional WorkOS Connect JWT + active-introspection profile and a nonroot persistent deployment kit
- Existing Claude Code planning adapter, with stricter provenance fixes

## OpenAI plugin packages

```sh
python3 scripts/package_release.py --kind local --output dist/rumbo-openai-0.3.43-local-plugin.zip
python3 scripts/package_release.py --kind source --output dist/rumbo-0.3.22-source.zip
```

The local archive includes portable root `plugin.json` and `mcp.json`, a compatibility manifest, workflow skills and a real stdio launcher. The installed server starts unbound. Its owner provisions approved aliases in `PLUGIN_DATA/projects.json`; the agent selects one alias once per process with a unique worker identity. Legacy `RUMBO_PROJECT_ROOT`, `RUMBO_ROLE` and `RUMBO_ACTOR` cannot configure this launcher. See [installed setup and lease limits](docs/INSTALLED-PLUGIN.md). No marketplace entry or installation is performed by packaging.

For the current Sites candidate, prepare a draft without inventing completed portal checks:

```sh
python3 scripts/package_release.py --kind review-draft \
  --mcp-url https://<your-site>.chatgpt.site/mcp \
  --output dist/rumbo-sites-review-draft.zip
```

This writes the ZIP and `dist/rumbo-sites-review-draft.readiness.json`. The draft uses Sites-specific skills, project keys, server-issued worker sessions and its actual review cases. It omits unresolved publisher identity, legal/support URLs and video. Its endpoint is currently owner-private; creating this archive proves no managed login, portal access or submission readiness. Node.js 24+ and the `jsonschema` developer dependency are needed for source-catalog and pinned-schema validation. See [the full packaging contract](docs/DRAFT-PACKAGING.md).

The legacy final-gated archive below is for the **Python remote profile**, not a way to promote the Sites draft. It retains the complete external-attestation requirements:

```sh
python3 scripts/package_release.py --kind submission \
  --production-config /path/to/verified-production.json \
  --output dist/rumbo-openai-0.3.21-public-review.zip
```

The script never uploads. Local packaging does not establish public eligibility. The public archive excludes Claude lifecycle hooks, app references and local execution. [Current official requirements and links](docs/SUBMISSION-REQUIREMENTS.md).

## Claude Code adapter and migration

The Claude adapter lives in `rumbo/` beside the engine modules (`.claude-plugin/`, `hooks/`, `skills/`, `scripts/record.py`), because the Claude directory submission reads the plugin from that path. It uses none of the engine code. It is versioned independently of the engine and the OpenAI plugin. Its installation remains:

```text
/plugin marketplace add scking21/rumbo
/plugin install rumbo@rumbo
```

To update an installed copy, refresh the marketplace and then the plugin from a shell:

```text
claude plugin marketplace update rumbo
claude plugin update rumbo@rumbo
```

Claude Code sessions on this repository, cloud sessions included, run the adapter from the checkout itself: `.claude/settings.json` wires its hooks through `.claude/hooks/rumbo.sh`, and `.claude/skills/commitments` links to its skill. Cloud sessions do not install plugins a repository declares, but they do run its project hooks. The hooks run whatever `rumbo/scripts/` holds on the checked-out branch, and the record is `.rumbo/record.json`, which git ignores.

Those commands access the revision actually on the remote; verify its branch/version before relying on candidate behavior. New engine state lives in `.rumbo/state.sqlite3`; legacy planning records remain `.rumbo/record.json`. Nothing is silently converted or deleted.

In 0.3, missing or unreadable transcripts now trigger the existing bounded Stop provenance warning/block behavior rather than silently skipping verification. Source checks respect `refs` and exclude done/rejected/replaced items. Missing/null refs use active items plus the objective; explicit `[]` uses only the objective. Historical records may need corrected refs. Read [migration details](docs/MIGRATION.md) and the [legacy specification](rumbo/SPEC.md).

Since 0.3.21 the hook that runs before a file write can hold that write once. Claude Code shows it as a `PreToolUse` hook error whose text starts with `rumbo:`. It lists the record's open problems and the undecided items that the write names, or, in a planning session with no record, asks the agent to start one; the agent then writes again. A session's writes are held at most three times for the record's lines, and once for a missing record ([details](docs/UPDATE-2026-11-26-write-hold.md)).

Since 0.3.67 the prompt hook proposes the sentences of the user's message that look like decisions, each with its exact words and a suggested status (`P1 [deferred] "Let's not book the ropes course yet."`), and `record.py add --from P1 --text "..."` records one as an item whose quote the Stop gate verifies. Proposals never block; unrecorded ones lapse ([details](docs/UPDATE-2026-12-15-decision-capture.md)).

Since 0.3.68 `explain` splits a failing budget's or schedule's overrun among its lines by the Shapley value, and names the lines whose removal alone would clear it, so the agent can tell the user where the overrun comes from without choosing a cut for them ([details](docs/UPDATE-2026-12-17-overrun-split.md)).

Since 0.3.72 the Claude hooks keep a local activity log (hashes, counts and times only, off with `RUMBO_LOG=0`) that `record.py report` summarizes ([details](docs/UPDATE-2026-12-17-activity-log.md)).

Since 0.3.70 `handoff` names outcomes that no check, artifact or source check measured, flags a required check that passes with a thin margin, and holds a pass on a quoted date like 4/3 that fails when read the other way round, so a COMPLETE handoff no longer hides how it was reached ([details](docs/UPDATE-2026-12-17-handoff-gaps.md)).

Since 0.3.71 a `finishes_by` check holds a chain of dependent tasks, each duration and date sourced from the user's words, and the engine's own forecast gives the finish, the margin in workdays and the critical path; a finish past the user's date holds a write and blocks a stop like an over-budget total. Since 0.3.74 a duration can be a range ("3 to 5 days") and the crew can work a six or seven day week; the check then says whether the plan is always, sometimes or never on time ([details](docs/UPDATE-2026-12-22-ranges.md)). `slip` recomputes it with hypothetical values and writes nothing ([details](docs/UPDATE-2026-12-17-finishes-by.md)).

## Verify

```sh
python3 -m unittest discover -s tests -v
python3 scripts/run_adapter_tests.py   # rumbo/tests, one process per CPU
python3 -m compileall -q rumbo scripts
```

The new tests cover real stdio and HTTP execution, restart, concurrent claims, stale evidence, principal isolation, malformed inputs, confined files, deterministic demo reproduction and extracted ZIP execution. Board source/Node runtime checks are separate from browser checks. Browser coverage and actual ChatGPT host integration are separate claims. The Sites candidate has its own synthetic Chromium suite and exact-commit CI; managed host authentication remains unverified. A read-only GitHub Actions workflow is included to run all tests with Chromium and fail on any skipped test; that CI run must be checked on the exact review commit, not assumed to have passed; [exact limits](docs/BOARD.md).

## Deployment and recovery

[Operations](docs/OPERATIONS.md) covers the nonroot/read-only container, persistent roots, request-limiting TLS proxy, status-only health, safe logs and exact setup gates. [WorkOS](docs/WORKOS.md) documents the optional strong-verification profile while the generic OAuth provider remains supported. [Backups](docs/BACKUP.md) are explicit operator actions, not automatic retention or self-service export. No service or credentials are provisioned by these files.

## Trust and limits

A passing receipt proves only its named condition. A matching hash proves byte identity, not correctness. A supplied report is not independently executed test evidence. A distinct reviewer principal gives attribution, not guaranteed organizational independence. The board cannot approve work.

Contracts and leases do not grant permission for any external action. The local CLI and ledger are within one trusted operating-system account. Hash chaining detects alteration relative to a preserved verifier/checkpoint, but an actor able to replace the database and verifier can replace history. There is no cryptographic witnessing, signature service, external checkpoint storage, model supervisor, universal agent enforcement, automatic repository sync or multi-project selector. The server uses one operator-provisioned project per authenticated subject; there is no automatic account/workspace signup. [Security details](SECURITY.md).

No Astra/Luna/Agents API/Decisions API integration or MCP Events is claimed. Deterministic tests and the core require no model service. Future instruction specialization would not be fine-tuning.

## Historical experiment

The original 20-run synthetic planning comparison measured version **0.1.0**, not this release or its multi-agent coordination. It suggested some schedule-conflict benefit while also showing invented facts, small samples and roughly doubled wall time. It is not evidence of 0.3 effectiveness. The full unchanged historical narrative and proposed research are preserved in [the 0.2.2 roadmap archive](docs/ROADMAP-HISTORY-0.2.2.md).

## Privacy and license

Local deterministic operation has no network requests. The Claude hooks keep a local activity log of hashes, counts and times that never leaves the machine and is off with `RUMBO_LOG=0`. The optional OAuth resource server sends presented access tokens to its explicitly configured authorization-server introspection endpoint. Connected AI hosts process tool output under their own terms. See [PRIVACY.md](PRIVACY.md).

The separate owner-private hosted candidate is deployed at v4 (Sites source `c477594`), with the tested owner-browser deletion and expired-session cleanup controls from GitHub source `efb8fa6`. Deletion removes project content but retains pseudonymous/linkable hash-derived guard keys indefinitely to prevent delayed uploads from restoring it. It does not erase exported/client copies or establish provider backup/log deletion timing. See [hosted data handling and retention](openai-sites/PRIVACY.md).

MIT, Copyright (c) 2026 scking21.
