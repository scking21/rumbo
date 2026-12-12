# Plan with limited parallel work

A project may have five independent tasks and only two people to do them. Use `impact --schedule PATH --slots 2` to find a feasible two-slot plan and see whether another assignment could finish sooner.

Start with the [workday example](SCHEDULE.md#try-the-demo). Keep its project and estimates. Run these commands in the same shell.

```sh
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" --slots 1
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" --slots 2 --if-accepted review
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" --slots 2 --if-accepted review --timeline > "$demo_root/slots.html"
```

The demo excludes Wednesday, January 13. It has a Monday, January 18 deadline. With only one slot, all ten days of work must run in sequence. Adding a second slot saves four workdays. Another slot would not help the review and release finish any sooner because those tasks have to run in order.

| Available slots | Current plan | If review were accepted | Deadline in preview |
| ---: | --- | --- | --- |
| 1 | Jan 25 | Jan 19 | 1 workday late |
| 2 | Jan 19 | Jan 15 | 1 workday early |
| Unlimited | Jan 19 | Jan 15 | 1 workday early |

Open the private HTML file to see the proposed assignment. Tasks are grouped by slot, then by start date. A delayed start is measured against the same task in the unlimited plan. Open the task to see the difference. Select **Preview** to see the second assignment on the same time scale. Slot numbers identify interchangeable capacity within each plan. They do not identify people.

## Read the bounds

The original `schedule` still contains the forecast without a slot limit. Read the extra `schedule.capacity` object for the constrained plan and `scenario.schedule.capacity` for its preview.

| Field | What it tells you |
| --- | --- |
| `slots` | Maximum simultaneous tasks, from 1 to 100. |
| `finish`, `workdays` | A finish with a concrete assignment and the number of working days through that date, including waits. |
| `lower_bound_finish`, `lower_bound_workdays` | No valid assignment can finish earlier under these assumptions. |
| `optimal` | True when the reported finish is proved earliest. |
| `tasks` | Each remaining task's `id`, one-based `slot`, inclusive `start` and `finish`, `workdays` and `delay_workdays` relative to its earliest unrestricted start. |
| `deadline_margin_workdays` | Signed margin for the proposed assignment. A negative value means this assignment is late. |

When a deadline is supplied, read `deadline_status` as well as the margin.

- **met** means the assignment finishes in time, or no work remains.
- **impossible** means even the lower bound misses the deadline.
- **unresolved** means this assignment misses the deadline and another one might still fit. Inspect the slot order before changing a commitment.

Without a deadline, both deadline fields are absent. Without work, both finish dates are null, both day counts are zero, and the margin is null if requested. Add `--deadline-options` when the deadline is on or after the start.

To [keep every remaining task](COMPRESSION.md), add `minimum_workdays` to your schedule along with a deadline. Read `schedule.capacity.compression` for the least time to save if you keep the displayed order on each slot. Reassigning tasks may change the answer.

## Compare deadline options

The demo needs two changes with one slot. The review must already be accepted, plus one of three other tasks. Accepting only the review would leave the plan one workday late. The equivalent two-slot plan could meet the deadline with the review alone.

```sh
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" --slots 1 --deadline-options
python3 -m rumbo --root "$demo_root" impact --schedule "$demo_root/schedule.json" --slots 1 --deadline-options --if-accepted review --timeline > "$demo_root/options.html"
```

| Tasks assumed already accepted | One-slot finish |
| --- | --- |
| `review` and `dependencies` | Jan 15 |
| `review` and `accessibility` | Jan 18 |
| `review` and `docs` | Jan 18 |

Look in `schedule.capacity.deadline_options` for the limited answer. In a preview, `scenario.schedule.capacity.deadline_options` counts only **additional** assumptions beyond your selection. The original `schedule.deadline_options` still describes unlimited slots. Open the timeline's **Deadline options** section to compare alternatives with their finish dates.

| Status | Interpretation |
| --- | --- |
| `on_time` | The current assignment fits. The minimum is zero. |
| `recoverable` | At least one tested combination fits. Check the count bounds before assuming any changes are necessary. |
| `out_of_reach` | Removing every open task would still leave at least `shortfall_workdays_at_least` workdays of delay. |
| `unresolved` | No fitting assignment was found and the lower bound leaves the deadline possible. |

Each example in `choices` has `assume_ids`, `workdays` and a `finish` date. A null finish means no work remains. With up to eight tasks remaining, the calculation finds the exact `minimum_count` and counts every smallest set in `minimum_set_count`. It displays up to five examples, ordered by earliest finish then task IDs.

With more tasks, the search may return just one feasible example. The minimum lies between `count_lower_bound` and the number of IDs in that example. A null `minimum_count` means the minimum is unproved or no set works. A null `minimum_set_count` means alternatives were not counted. Only originally open tasks can be assumed accepted. None of these comparisons changes a decision.

### Why the count is a lower bound

A task required in the unlimited calculation must also be absent from the remaining work here. For each release date, all tasks that become available on or after that date must fit between then and the deadline. Check these windows from latest to earliest. When a window is overloaded, remove the longest eligible task in it until the load fits. Each removal saves as much time as any other single choice in every larger window still to come. Earlier, tighter windows already fit. This gives a lower bound because it leaves out constraints such as uninterrupted work and waiting on other tasks.

Small plans test every combination at the first feasible count using the exact scheduler. Larger plans try the window selection and sample groups of long tasks. With 9 to 24 remaining tasks, a gap between the count bounds triggers up to 24 more trials, starting with the smallest count still possible. The bound increases only when every group at that count is proved too late. An untested group or an [unresolved schedule](#read-the-bounds) leaves the count open. Only a concrete schedule establishes that an example fits.

## What the calculation assumes

Every task occupies one slot continuously on working days from its start through its finish. A slot can run only one task at a time. All slots share a working calendar. Predecessors finish before their dependents start. A `not_before` date can delay a task further. Use a different model if your work depends on named skills, simultaneous people on one task, individual calendars or part-time assignments.

The calculation sometimes leaves a slot empty on purpose. Consider two five-day tasks available Monday and one ten-day task available Tuesday, with two slots. Start both short tasks on Monday and the long task must wait until next week, for a total of 15 workdays. Save a slot for Tuesday and run the short tasks in sequence on the other slot. All three finish in 11 workdays.

## How Rumbo checks the finish

1. Find each task's earliest start and the work still needed on its longest downstream path. A group starting no earlier than workday *h* with at least *t* days still needed after each member must fit all its work between those two limits. Divide its combined duration by the slot count, round up and add *h* and *t*. Take the strongest such bound together with the dependency path bound.
2. Check how indivisible tasks fit. Among the five longest tasks on two slots, one slot must do at least three. The three shortest of those five give a lower bound on that slot's load. Apply the same reasoning to every group of the longest tasks.
3. Try several orders that favor early starts, long paths or different task lengths. Insert each task in a gap large enough to hold it. Keep the best feasible finish. If that date meets the lower bound, it is optimal.
4. For up to eight remaining tasks, search the remaining possible start orders when needed. For a fixed order, moving earlier tasks to their first feasible starts cannot delay the next available slot. This covers simultaneous starts and deliberate waiting. The search skips branches that cannot beat the current finish. For larger projects with an open gap, try the [two-slot calculation](#two-slots-with-independent-tasks) when applicable. Otherwise try packing tasks backward from the end. This gives priority orders that consider the work still needed after each task. Rebuild each candidate forward with the actual release dates, dependencies and free slots. Keep it only if it finishes earlier. A gap can still remain.
5. In a preview, removing work can change a priority order. When a new assignment has an open gap, also try starting the remaining work as early as possible in the original slot order. If the backward pass improved the original plan, try both its earlier and its improved order. Removing work can make the earlier order a better fit. A preview can always retain a feasible finish at least as early as the current plan.

## Two slots with independent tasks

Suppose nine tasks take 8, 4, 6, 7, 6, 3, 6, 3 and 7 workdays. Assigning the next longest job to the first free slot can leave one slot working for 26 days. Splitting the first four tasks from the last five gives each slot exactly 25 days. With 50 workdays to share, 25 is the earliest possible finish.

The same calculation works when tasks become available on different dates. It applies whenever no dependency edges remain, including after a preview.

1. Try a finish between the lower bound and the current feasible finish. Starting with the last tasks to become available, consider assigning each task to either slot.
2. Track the possible totals of work on the first slot. The other slot gets the remaining work. At each release date, drop any split where either slot needs more days than remain between that date and the proposed finish.
3. Every surviving split can fit. Pack each slot backward from the finish, taking the latest releases first. The checks ensure that no job starts before its release. Search earlier finishes until the earliest feasible day is known, then reconstruct the assignment and start each job as early as its slot allows.

The search uses a bit per possible load. To bound memory, it runs when the number of remaining tasks times one plus their combined workdays, calculated as `tasks × (1 + workdays)`, is at most 8,000,000. Calendar gaps and previously selected tasks do not contribute to that limit. For larger inputs, check `optimal` and the bounds as usual. Proving a finish for one assignment problem does not count all the ways to change a deadline.

This is a read-only estimate. No task is claimed or accepted, and the result does not establish how long real work will take.
