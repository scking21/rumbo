# Keep every remaining task

A plan is late. Could you meet the deadline by finding time within the work, while keeping the review and every other task? Add `minimum_workdays` to your [schedule file](SCHEDULE.md#supply-your-own-estimates) and include a deadline. Rumbo finds the least total reduction in task durations under those assumptions.

## Try the demo

First create the [demo project](SCHEDULE.md#try-the-demo). Use a separate file to compare shorter estimates.

```sh
cat > "$demo_root/shorter.json" <<'JSON'
{
  "start": "2027-01-11",
  "workdays": {
    "accessibility": 1, "dependencies": 2, "docs": 1,
    "release": 2, "review": 4
  },
  "days_off": ["2027-01-13"],
  "not_before": {"accessibility": "2027-01-14"},
  "deadline": "2027-01-18",
  "minimum_workdays": {"review": 2}
}
JSON
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/shorter.json" --slots 1
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/shorter.json" --slots 1 --timeline > "$demo_root/shorter.html"
```

| Plan | Finish at current estimates | Best finish at the supplied minima | What would meet January 18 |
| --- | --- | --- | --- |
| Unlimited slots | Jan 19 | Jan 15 | Shorten the four-day review to three days |
| One slot in the displayed order | Jan 25 | Jan 21 | Even a two-day review leaves the plan three workdays late |

The timeline shows the plan you requested. Open **Keep every remaining task** below the chart to read the comparison. The chart and estimates stay unchanged. The report includes task information, so keep the file private.

## Choose which estimates can change

- Give each flexible task a positive whole number of workdays no greater than its original estimate. Set the shortest duration you consider realistic. Every other task keeps its full estimate. An empty object holds all durations fixed.
- Use only unaccepted task IDs from the current snapshot. Include estimates for any tasks in a preview. A preview compares the work remaining after those hypothetical acceptances.
- Supply a deadline on or after the requested start. Dates use the same workweek, days off and earliest starts as the original plan. Dependencies still apply. Finishing one task sooner can let others start sooner.
- A **task-day** is one workday saved on one task. If two independent tasks must both finish one day earlier, that costs two task-days. If both depend on one shared task, shortening that task by a day might suffice. A day counts the same on every task. The sum measures changes to estimates, regardless of staffing or expense.

## Read the result

Look at `schedule.compression` for the unlimited plan and `schedule.capacity.compression` for a [limited assignment](CAPACITY.md). With `--if-accepted`, the corresponding results also appear in `scenario.schedule`.

| Status | Meaning |
| --- | --- |
| `on_time` | No change is needed. The minimum is zero. |
| `recoverable` | `minimum_reduction_workdays` gives the smallest total saving. The entries in `changes` are one solution to apply together. Other solutions may tie. |
| `out_of_reach` | Even all permitted savings fall short by `shortfall_workdays`. The minimum and proposed finish are null. |

`earliest_finish` uses every minimum duration. `finish` is the finish after just the displayed changes. Both dates are null if nothing remains. A change lists the task ID and its original and proposed durations in `from_workdays` and `to_workdays`.

Check `basis` before ruling out a date. With `dependencies`, independent work can run in parallel. With `fixed_slot_order`, each task stays on its assigned slot and after the previous task on that slot. Start dates may move earlier. Changing assignments or reordering tasks might meet the date with less effort. A new forecast with edited estimates can choose a new order.

The separate [deadline options](SCHEDULE.md#find-what-would-meet-a-deadline) calculation explores hypothetical acceptances at the original durations. Neither comparison changes work, evidence or approvals.

## How the minimum is proved

Each task has a start and an end. Connect each end to its successors, adding the previous task on each slot when the order is fixed. Connect the project start to each task with its release delay and each task end to the project finish. Every path must fit by the deadline. Running this calculation with the shortest durations first identifies impossible dates.

For each flexible task create two parallel edges. One can contribute its full duration to just one path. The other can contribute its minimum to any number of paths. A path exceeding the deadline must save at least its excess using the full-duration edges it contains. Those edges cannot count twice. Summing the excess of a collection of paths gives a lower bound.

The solver adds the longest available path, allowing earlier paths to be rerouted through reverse edges. A direct edge as long as the deadline keeps the final event at least that late. When no path is longer, the event times give a feasible set of durations. Each saving occurs on a used full-duration edge. Every used edge has a reverse edge, so its event gap cannot exceed the duration it contributed. Used minimum edges and ordering constraints are therefore tight. The total saving equals the path bound. This also explains why the solver can work with very long estimates without advancing one day at a time.

For background, see [Carnegie Mellon’s time and cost model](https://www.cmu.edu/cee/projects/PMbook/11_Advanced_Scheduling_Techniques.html) and [Hochbaum’s discussion of network flow and project scheduling](https://arxiv.org/abs/1610.04012).
