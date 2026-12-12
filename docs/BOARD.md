# Acceptance board

`rumbo/web/board.html` is one self-contained, read-only HTML resource. It has no
package install, external assets, telemetry, or write/approval tool. The server
returns it as `text/html;profile=mcp-app` to capable MCP hosts.

## What the board shows

The board follows goal → task → artifact → evidence → human decision. It includes:

- Original request, constraints, contract revision, and named decision owner
- Filterable task states with keyboard-operable selection; filtering keeps the
  selected detail open and labels it when it is outside the current filter
- Exact acceptance check values, keys, and manual-review prompts
- Artifact path, revision, maker, size, and SHA-256
- Deterministic receipts separated from attributed reviewer assertions
- Revision/digest-invalid historical records and superseded decisions
- Recorded decision requests, without implying that their resolution is tracked
- Demo labeling whenever the source snapshot has `demo: true`
- Explicit last-snapshot warning when a refresh fails
- Copy handoff, with a selectable text fallback if clipboard access is unavailable

The summary counts come from the engine's snapshot, not browser-side acceptance
logic. “Checks passed” is never labeled as human acceptance. A local hash chain
checks record consistency; it does not independently prove real-world correctness
or authenticate a human beyond the engine's configured principal boundary.

## Preview dependency changes

Open **Preview dependency changes** on a verified board with blocked work. Select any combination of open tasks. The preview assumes those tasks have been repaired as needed and accepted. It lists work that could start immediately and the prerequisites that still stand in the way. When two tasks have the same title, use the ID to tell them apart.

One parallel round finishes every task that can run at its start. The figure for the whole project includes the last task. The figure for an individual waiting task counts only the rounds before it could start. A round has no fixed duration. See the [CLI example](IMPACT.md) to reproduce a preview.

Selecting a task here never records acceptance, changes the reported counts or adds assumptions to the copied handoff. Clear the preview to compare another set. Refresh discards all selections, including after a failed read.

## Follow blocked work

Choose **Blocking work · by impact** to see open tasks that other work depends on. Select a task to see what is waiting on it. From a blocked task, **Where to start** jumps over blocked intermediates to the open prerequisites. The filter stays in place. Refresh recomputes the links from the new snapshot.

Each blocked task contributes one point. Follow its unfinished dependencies until you reach tasks that can be worked on now. Ignore accepted branches and count each remaining prerequisite once, even when several paths lead to it. Split the point equally among those prerequisites. The waiting count includes every affected task. The impact score divides credit for shared work.

For example, two tasks each depend on A, and a third task depends on both of them and B. A gets two whole points and half of the third. B gets the other half. The scores sum to three, the number of blocked tasks. Ties use task ID order.

Run `python3 -m rumbo --root "$project_root" impact` for the exact shares, direct dependencies, next tasks and current ledger head. This reads an existing project without creating storage or changing the ledger. It uses the same live artifact and acceptance checks as a snapshot. Impact describes which work depends on a task. Effort, urgency and the owner's next decision remain separate.

## Standalone local mode

A top-level page reads `GET /api/state` on the same origin and only on load or an
explicit Refresh. It omits credentials and does not include API tokens. The
server's standalone preview serves synthetic demo state; it does not expose an
unauthenticated private-project board. Real project state travels through the
MCP host's authenticated bridge.

## MCP Apps bridge

The implementation follows the stable
[MCP Apps 2026-01-26 specification](https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/2026-01-26/apps.mdx):

1. The embedded view sends `ui/initialize` with `appInfo`, empty privileges, inline
   display support, and protocol version `2026-01-26`
2. It checks the negotiated version, applies a bounded light/dark theme, and sends
   `ui/notifications/initialized`
3. The initial state comes from the host's `ui/notifications/tool-result` with
   `params.structuredContent`. It does **not** duplicate that initial tool call
4. Explicit Refresh calls `tools/call` with name `rumbo_state` and empty arguments,
   only when the host advertises `serverTools`
5. It emits deduplicated `ui/notifications/size-changed` messages, handles partial
   host context/theme updates, ping, and resource teardown

Messages must come from the parent window. After the initialize response the
view also pins its origin (including the opaque `null` origin used by some
sandboxes). Unrecognized messages are ignored. Host CSS/fonts are not injected.
The bridge has 10-second request timeouts. An unsupported negotiated version
stops initialization with an explicit message. The view accepts the standard
CallToolResult directly and tolerates a `result` wrapper for compatible hosts.

All untrusted values use `textContent`, not HTML interpretation. Artifact paths
are displayed as text, not executable or downloadable links. The restrictive
page CSP allows inline code/style and same-origin data reads, with no image/font,
object, form, or base-URL capabilities. The host's resource CSP further restricts
network access for the embedded view.

## Verification

Run the always-available Python source checks and optional Node runtime checks:

```sh
python -m unittest discover -s tests -p test_board.py -v
```

The Node tests execute the production script against a minimal DOM adapter. They
cover rendered provenance, real `Engine.snapshot()` schema compatibility, exact
criteria, bridge handshake/no duplicate initial fetch, explicit refresh, spoofed
message rejection, unsupported versions, filtering, copying, stale refresh
warnings, historical digests, superseded decisions, and recorded requests. These
are behavior checks, **not a browser layout or accessibility audit**. Node is a
test-only convenience; it is not required to run Rumbo or the board.

For real browser regression checks on a machine with Playwright and Chromium:

```sh
RUMBO_BROWSER_TESTS=1 python -m unittest discover -s tests -p test_board.py -v
```

The browser suite covers rendering, selection, filtering, keyboard navigation, copying, dependency previews, error recovery, narrow layouts, hostile text and the iframe bridge. One test uses Rumbo's own HTTP handler and a real change to a demo artifact. It checks that Refresh shows stale acceptance. The other cases use a temporary fixture server.

Browser checks are off by default. For a local run, use a development environment with the [Playwright version used in CI](../.github/workflows/verify.yml) and its Chromium build. The application runs without either dependency. The strict CI job runs the browser tests, fails on a skipped test and stores synthetic screenshots for one day. Check the run for the commit you plan to use.

### Coverage limits

Neither fixture screenshots nor real local-backend CI establish actual ChatGPT host behavior, live OAuth sign-in, a full screen-reader audit or production deployment. These are coverage limits, not universal release gates; a full screen-reader audit is not a published prerequisite to plugin submission. No new dashboard work is planned. Existing useful UI remains supported.
