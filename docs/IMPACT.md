# Preview which tasks would open

Run `impact` on an existing project to see the [current blocker ranking](BOARD.md#follow-blocked-work). Add `--if-accepted TASK` for each open task you want to try together. This is a local, read-only calculation. It records no decision and grants no permission.

Parallel rounds count steps. With remaining work estimates, use a [workday forecast](SCHEDULE.md) to compare dates, find critical tasks and measure deadline margin.

## Try the demo

From the source directory, create a synthetic project in a new temporary folder. Skip the first two commands if you already have a demo at `$demo_root`.

```sh
demo_root="$(mktemp -d)"
python3 -m rumbo --root "$demo_root" demo
python3 -m rumbo --root "$demo_root" impact --if-accepted review
python3 -m rumbo --root "$demo_root" impact --if-accepted review --if-accepted dependencies
```

The demo release needs both a review and a dependency check. Previewing the review alone leaves the release waiting for `dependencies`. It still takes two parallel rounds to finish the project. The second preview adds this `scenario` to the real snapshot report.

```json
{
  "assumed_ids": ["dependencies", "review"],
  "newly_unblocked_ids": ["release"],
  "remaining": [],
  "rounds_before": 2,
  "rounds_after": 1
}
```

The release could start immediately. It still needs work and an owner decision. The demo dependency check currently fails, so its preview assumes the issue was resolved first.

## Read the result

- Choose IDs from the current `next_tasks`. Repeated IDs count once. Already accepted, missing or blocked IDs invalidate the whole scenario. Refresh `impact` and select open tasks again. If you choose a stale or rejected task, the preview assumes any necessary repairs, verification and later acceptance.
- `newly_unblocked_ids` lists only tasks whose direct prerequisites would all be accepted. In a chain A → B → C, trying A opens B. C still needs B. Its entry in `remaining` has `missing_ids` of `["B"]` and `rounds` of 1.
- `remaining` lists only tasks that would still be blocked. Their `rounds` count the parallel steps until each can **start**. An empty list can still leave open work. IDs and entries are sorted by task ID.
- `rounds_before` and `rounds_after` count the steps to **finish all work**, including the final tasks. Each round assumes every task with no outstanding prerequisites at its start can reach acceptance together. Accepted tasks take zero rounds. Each unfinished task takes one more round than its slowest unfinished prerequisite. No time or staffing estimate is implied.

All other fields, including the ledger head, status, next tasks and rankings, refer to the actual snapshot. Run the preview again if the contract, evidence or decisions change.
