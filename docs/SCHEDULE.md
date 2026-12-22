# Forecast a finish date

Use `impact --schedule PATH` to find the earliest finish under your estimates, see which tasks have room to slip, and compare [acceptance scenarios](IMPACT.md). The forecast reads one project snapshot. It changes no tasks, decisions or evidence.

## Try the demo

Run these commands from the source directory. The first two create a synthetic project in a temporary folder.

```sh
demo_root="$(mktemp -d)"
python3 -m rumbo --root "$demo_root" demo
cat > "$demo_root/schedule.json" <<'JSON'
{
  "start": "2027-01-11",
  "workdays": {
    "accessibility": 1,
    "dependencies": 2,
    "docs": 1,
    "release": 2,
    "review": 4
  },
  "days_off": ["2027-01-13"],
  "not_before": {"accessibility": "2027-01-14"},
  "deadline": "2027-01-18"
}
JSON
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json"
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" --if-accepted review
```

The second `impact` command uses the same estimates to report both forecasts.

| Report field | Earliest finish | Workdays | Margin | Critical tasks |
| --- | --- | ---: | ---: | --- |
| `schedule` | 2027-01-19 | 6 | −1 | release, review |
| `scenario.schedule` | 2027-01-15 | 4 | +1 | dependencies, release |

The release waits for both review and the dependency check. The review runs Monday, Tuesday, Thursday and Friday because Wednesday is off. If the review were already accepted, the dependency check would set the pace and the release could start Thursday. Previewing just the dependency check would leave the January 19 finish unchanged.

## Supply your own estimates

Get a blank sheet for an existing project with this command. Save its output to a new file, then fill in the null start date and every null duration.

```sh
python3 -m rumbo --root "$project" impact --schedule-template
```

The generated `contract` field records the project ID and contract revision. Leave it in place to catch changes even when the task names stay the same. A hand-written file without that field checks only the set of open task IDs. Neither check proves the estimate is still realistic. Review it whenever the work changes.

Use a UTF-8 JSON object up to 128 KiB. All dates use `YYYY-MM-DD` in years 0001 through 9999.

- **Required** `start` is the earliest project date. Work can start that day if it is a workday.
- **Required** `workdays` maps every unaccepted task ID to a positive integer. Estimate remaining work through acceptance, including any repairs and reviews. Include blocked tasks and every ID passed to `--if-accepted`. Omit already accepted tasks. Refresh the file when IDs or acceptance change.
- **Optional** `days_off` lists up to 10,000 dates to exclude. The calendar uses Monday through Friday unless `workweek` says otherwise. Duplicate dates and weekends have no extra effect. List any holidays you observe.
- **Optional** `workweek` is 5 (Monday through Friday, the default), 6 (through Saturday) or 7 (every day).
- **Optional** `not_before` maps any subset of the same IDs to inclusive earliest start dates. A task waits for both its date and its prerequisites.
- **Optional** `deadline` is the last acceptable finish date. It sets the margin and enables deadline comparisons. It never changes the task dates.
- **Optional** `minimum_workdays` maps the tasks you can shorten to their shortest realistic durations. With a deadline it adds a [comparison that keeps every remaining task](COMPRESSION.md). Unlisted estimates stay fixed.

## Read the dates and slack

Each task occupies its entire final workday. Its dependents can start on the next workday. By default independent tasks run in parallel with no staffing limit. Use [`--slots N`](CAPACITY.md) to compare that forecast with a feasible assignment for a smaller team. The result is an optimistic forecast under those assumptions. Actual acceptance still requires the owner's decision.

- `start` echoes the requested project date. Each row in `tasks` has the task's earliest working `start`, inclusive `finish`, and estimated `workdays`. Project `workdays` counts working dates from the requested start through the last finish, including waits for release dates.
- `slack_workdays` measures how long that task alone could slip without moving the earliest project finish. The calculation works backward from that finish, taking the tightest limit from each task's successors. Tasks may share slack, so adding their values can overstate the time available.
- `latest_start` is the last day that task alone can start with the deadline still met. It appears when the forecast meets the deadline.
- `critical_ids` lists all zero-slack tasks, including ties across parallel paths. IDs and task rows are sorted by ID.
- `deadline_margin_workdays` counts working dates after the forecast finish through the deadline. A negative value means the forecast is late. A Friday finish against a Sunday deadline has zero workdays to spare.
- With no work left, the forecast shows zero workdays, empty lists and a null finish. The margin is null if a deadline was supplied. Without a deadline, both deadline fields are absent.

## Find what would meet a deadline

Run this against the demo above.

```sh
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" --deadline-options
```

The review is the only task in `required_ids`. If it were already accepted, the plan would finish January 15. The earliest finish after assuming **all** open tasks were accepted is January 12. The release still needs two days. A January 11 deadline would be out of reach.

Supply a deadline on or after the requested start. The calculation below assumes unlimited slots. Add `--slots N` for [a second answer with limited capacity](CAPACITY.md#compare-deadline-options). Read `schedule.deadline_options` in the current plan and `scenario.schedule.deadline_options` for any `--if-accepted` preview. In the preview, the required IDs are **additional** assumptions beyond the selected tasks.

| Status | Meaning |
| --- | --- |
| `on_time` | No further assumptions are needed. The list is empty. |
| `recoverable` | Every task in `required_ids` must already be accepted for this deadline to work. Together they suffice under the stated estimates. |
| `out_of_reach` | Even removing every open task leaves a `limiting_path` that runs past the deadline. `shortfall_workdays` measures the remaining gap. The list of required IDs is null. |

`earliest_finish` assumes every originally open task is accepted. When the deadline can be met, `finish_with_required` uses only the selected and required tasks. A null finish means no work remains. Blocked tasks stay in the calculation even if a preview makes them ready. The results describe hypothetical dependencies. Keep the actual review, evidence and owner decision requirements in force.

### Why this works

Consider the longest path from each remaining task to the end of the plan. Start that path at the later of the project start and the task’s own earliest permitted date. Include the starting task's duration. The latest finish among those paths is the project finish. This also accounts for a delayed task that must wait even if all its predecessors finish early.

An open task has no unaccepted predecessor. Assuming it is accepted removes only paths starting there. If a path from a blocked task already ends too late, no combination of open tasks can meet the deadline. Otherwise every open task with a path ending too late must be removed, and removing all of them is enough. The backward pass for slack already gives each path’s remaining length, so the extra work is one scan of tasks and dependencies.

## Open an offline timeline

Use a new private file for the report. The shell opens the output before Rumbo reads the estimates. Keep the two paths separate.

```sh
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" \
  --if-accepted review --deadline-options --timeline > "$demo_root/forecast.html"
```

Open `forecast.html` in a browser. Select **Preview** to compare both plans on a common workday scale. Use the arrow keys with the plan switch focused. Open a task for its ID, exact dates, duration and slack. Expand **Deadline options** for the explanation.

The blue bars show critical work. Teal bars have room to slip, with hatching showing how much. The dashed line marks the end of the deadline's last working day when it lies on the chart. Longer plans group workdays into intervals labeled by the first working date. Very short tasks can be smaller than a pixel. Read the task details for exact values.

The UTF-8 HTML replaces JSON on standard output. It contains the project ID, revision, task titles and IDs, dates and estimates. It leaves out review notes and artifact contents. The file needs no scripts, network or running server. It shows a snapshot. Generate a new one when the plan changes.
