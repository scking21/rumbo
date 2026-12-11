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
- **Optional** `days_off` lists up to 10,000 dates to exclude. The calendar uses Monday through Friday. Duplicate dates and weekends have no extra effect. List any holidays you observe.
- **Optional** `not_before` maps any subset of the same IDs to inclusive earliest start dates. A task waits for both its date and its prerequisites.
- **Optional** `deadline` is the last acceptable finish date. It changes only the margin calculation.

## Read the dates and slack

Each task occupies its entire final workday. Its dependents can start on the next workday. Independent tasks run in parallel with no staffing limit. The result is an optimistic forecast under those assumptions. Actual acceptance still requires the owner's decision.

- `start` echoes the requested project date. Each row in `tasks` has the task's earliest working `start`, inclusive `finish`, and estimated `workdays`. Project `workdays` counts working dates from the requested start through the last finish, including waits for release dates.
- `slack_workdays` measures how long that task alone could slip without moving the earliest project finish. The calculation works backward from that finish, taking the tightest limit from each task's successors. Tasks may share slack, so adding their values can overstate the time available.
- `critical_ids` lists all zero-slack tasks, including ties across parallel paths. IDs and task rows are sorted by ID.
- `deadline_margin_workdays` counts working dates after the forecast finish through the deadline. A negative value means the forecast is late. A Friday finish against a Sunday deadline has zero workdays to spare.
- With no work left, the forecast shows zero workdays, empty lists and a null finish. The margin is null if a deadline was supplied. Without a deadline, both deadline fields are absent.
