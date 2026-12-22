---
name: review-change-impact
description: Use when an artifact changes after checks have run and the team needs to decide which checks to rerun without assuming every previous result is invalid.
---

# Review a changed test basis

Rebuild a narrow verification queue, not an acceptance verdict. Rumbo's project impact preview answers a different question: which tasks would an owner decision unblock?

1. Recover the agreed project and the last reviewed check-to-artifact map from before the change. Do not let the candidate supply its own map. Include shared fixtures, generated assets, environment and toolchain identities whenever they affect a check. Verify identifiers against actual artifacts; names and timestamps alone are not versions.
2. Independently inventory the current asset identities for the same project. The shared `basis` is the **identity of the approved mapping**, not the current source revision. Capture **all** assets, including unchanged, added and deleted ones. If you cannot do so, do not infer an unchanged basis.
   For a known, finite Git subtree, avoid hand-copying changed paths. Run `python3 scripts/rehearse.py inventory REPO FULL_COMMIT RELATIVE_SUBTREE PROJECT MAP_ID` separately for the reviewed and current commit. Save stdout as the manifest and stderr as the capture receipt. Confirm receipt commit and literal subtree against the independently accepted job. Add the original manifest’s assets to the trusted map; use the current manifest directly for recheck. The helper reads local Git tree objects, including file modes and link/submodule object IDs, not any link target or submodule contents. It never fetches or executes the worktree. A completely missing subtree is held, not interpreted as an approved deletion. Widen the independently authorized scope if required.

   **Limits:** This capture excludes untracked and uncommitted work, environment, generated outputs not committed in the subtree, and other paths. A match or valid object ID does not show that the subtree or dependency map covers the job. Review other required surfaces separately. Do not include secrets or identifiers in shared receipts.
3. In this package, run `python3 scripts/rehearse.py recheck trusted-map.json current-assets.json`. File paths are explicit. The helper does not invoke any stated check or write any files.

Example trusted map and current inventory (schematic revision IDs):

    {"project":"demo","basis":"map-v1","assets":{"schema":"a","catalog":"b","theme":"c"},"derives":{"catalog":["schema"]},"checks":{"offline":["catalog"],"colors":["theme"]}}
    {"project":"demo","basis":"map-v1","assets":{"schema":"new","catalog":"b","theme":"c"}}

Here the queue includes offline because the catalog depends on the changed schema, even if its saved bytes are unchanged. Colors has unchanged *declared* inputs. A check that appeared to pass using the old catalog is not evidence that the new catalog works. Confirm regenerated output before testing it.

**Before scheduling work:** `recheck` lists impacts on the old basis, not commands to rerun tests. Recover the latest accepted evidence for each impacted check on this exact target, scope, inputs and environment. If a newer accepted receipt already covers it, preserve it; do not rerun or reopen it based on this historical plan. The report never authorizes a start, settles a terminal condition, grants access or supplies missing acceptance.

- Exit 0 lists affected checks and checks with unchanged declared inputs; the default reuse decision remains **hold for unverified coverage**. It does **not** validate prior receipts, prove the mapping complete or waive any release check. Verify that prior evidence is current and fits the exact required surface before considering reuse.
- Exit 1 holds reuse. Establish ownership and check coverage for each unmapped change; do not discard it to get a clean result. Independently authorized work may continue only after checking the latest receipts and any applicable stops; a mapped impact is not permission to start a test.
- Exit 2 yields no plan. Repair the specific malformed, foreign or stale mapping before using it.

If a check definition, generator, tool or runtime changed but was never in the map, treat the map as incomplete. Never silently edit an approved baseline to justify an earlier result. Route newly identified scope through the normal contract review.
