---
name: commitments
description: Keeps a record of what the user has actually decided, drafted, or is still exploring, and checks times, dates and budgets; use it in multi-step work where decisions accumulate.
---

# Commitments

Maintain a decision record so later steps do not treat a draft as a decision, or
miss a scheduling conflict. The record is a memory aid, nothing more.

## Inputs and outputs

- Record file: `.rumbo/record.json` in the user's project.
- All subcommands: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record.py" <sub> --record "<record path>"`.
- `init --objective TEXT --quote - <<'QUOTE'` — create the record with the goal and the user's own words, then a line with the user's exact words, then a line `QUOTE`; refuses to overwrite. Always pass the user's words through `--quote -` with a quoted heredoc (`<<'QUOTE'`); inside double quotes the shell rewrites `$` amounts and backticks.
- `validate` — print `RECORD_OK`, or one fault line per problem.
- `check` — validate, then print `PASS`/`FAIL` per check, `REPLACED` for a check a newer one replaces, and `DROPPED` for one a decision dropped; exit 1 if any check fails or is unsourced.
- `explain --review-roles` — read JSON margins and quantity limits. On `REVIEW`, compare the sensitive fields with the current quotes. A hypothetical swap shows a risk and never changes the record.
- Add `--review-pairings` to `explain` or `handoff` for multiple unit prices. If a different quantity assignment breaks a limit, verify each pairing in the quote. Never substitute the cheapest combination.
- `handoff --review-roles --root "<absolute project root>"` — for uncertain prices, check budgets named in `required_checks`. On state `review`, compare the named fields with the source quote.
- `handoff --root "<absolute project root>"` — emit the exact record SHA-256, target, every requested outcome and current bound-artifact observations; `CONTINUE` or `BOUNDED` exits 1, `COMPLETE` exits 0. For the standard project record, `HANDOFF_PROJECT_MISMATCH` exits 2. Recover both paths from the intended project and retry. Add `--reviewed-record-sha256 DIGEST` to hand off only the record you reviewed: if its bytes changed since, `HANDOFF_RECORD_CHANGED` exits 2.
- `show [--max-chars N]` — compact summary; silent when no record exists.
- `add --from P<n> --text "<what it decides, in your words>"` — record a proposal the prompt hook showed (`P<n> [status] "<the user's sentence>"`), with the user's exact sentence as the quote; `--status`, `--scope` or `--replaces ID` change the suggestion. Record a brief's rules together in the user's own words with `add --from P1-P8` (ids and ranges, no `--text`). For words that were not proposed, `add --quote - --text "..." --status STATUS <<'QUOTE'`, then the user's exact words, then `QUOTE`. `pending` lists the proposals not yet recorded; `dismiss P<n>` marks one that is not a decision.
- Use `corrections --record PATH --trace` to review a possible reversal. Supply only authorized relevant user turns, including the original quote, in a chronological JSON array on stdin. Compare `pending` with the exact wording at the one-based `source_turn` and `change_turn`. Check `mentions` for other references, including questions. On `quote_missing`, recover the original wording. Never infer permission from this report or search session files. An empty result can miss a change.
- Use `lookup --record PATH --title TEXT` for a complete current or former item title. Check the status, scope and wording of **each** current result. Follow `--item` pointers and raise `--max-chars` if the report counts omitted matches. A missing result leaves the question open.
- `lookup --question TEXT` finds candidate items for a question. Ask “What did we decide about Osprey?” with the full old title, ask “What replaced Osprey?” or include an old item ID to follow recorded replacements to current items. `lookup --item ID` opens that item's own stored wording, status and scope.
- `stop-gate` — read the Stop hook input on stdin; block up to three times per session while checks or provenance remain unresolved. A failing or unsourced check that your reply already states (see Stopping) does not block. If the problems are unchanged when you stop again right after a block, the stop passes; at a later turn's stop, unchanged problems get a one-line status block.
- Exit codes: 0 clean, 1 content problem, 2 tool or I/O problem.

## On another computer

A cloud computer starts from a fresh clone without `.rumbo/`, and may run no hooks. When no `rumbo` line has
appeared in this session, run `doctor`: it says what works here and the commands to run by hand (`show` before each
answer, `finish` with the reply on stdin before you end). When a brief holds a rumbo capsule, pass its lines to
`resume` on stdin before anything else. Before the work moves to another session or computer, run `carry` and put
all its lines in that session's brief, never in a public place; ask that session to end with its own `carry`. On a
`REVIEW` line, ask the user which decision stands. On `JOIN_UNSETTLED`, compare both and rerun with `--prefer`.
Where the session start lists records that earlier sessions kept, and the user's request continues one, run the
`restore` command printed beside it before you answer or start a new record; on a computer with a keep, each Stop
saves the record there by itself.

## When to start

Run `init` the first time the user sets a multi-step goal, passing the user's
own words verbatim through `--quote -` with a quoted heredoc (`<<'QUOTE'`),
since inside double quotes the shell rewrites `$` amounts and backticks. The objective is what the user is trying to
achieve. Constraints, cautions and limits go in items, never in the objective.
If a hook line says "no decision record yet", decide whether this is multi-step
work with decisions; if it is, run the init command it prints with the user's own
words; if not, ignore it. Keep the `--transcript` part: init then lists the
decisions the user has already stated, ready for `add --from P1-P<n>`. A record with only its objective checks nothing: once you start
one, record the decisions the user has already made, and keep adding them.

## When to update

Update only when a message adds, narrows, replaces, defers or rejects something
that affects later work. Do not atomize every sentence into an item.
When the prompt hook shows proposals (`rumbo: this message may hold decisions`),
record each one that affects later work with `add --from P<n>`, checking its
suggested status against the status rules below and passing `--replaces` when it
changes an item (`may change` names the likely ones). Skip the rest: they lapse.
When a rule bans exact text ("no Co-Authored-By lines", "never use em dashes"),
`add` prints a `never` command; run it if the text is right. A write or command
with that text is then held once, before it goes through.
When a proposal shows a day (`until Mon 2027-01-04`), check it against the
user's words; `--due YYYY-MM-DD` or `--due none` corrects it. When the prompt
hook says that the day of a decision has come, mention it in one line and record
the answer: a new item that `--replaces` it, or status `done`.
A later session in the same project keeps the same record: go on updating it
there. When the Stop gate reports `record: BEHIND`, two or more of the
session's messages give amounts that no item holds; record what the user
decided, proposed or asked in them, with their words, and update the checks
they change.

For multi-deliverable or delegated work, add a top-level `target` naming the exact project or artifact target and one top-level `outcomes` row per requested result. Each row needs `id`, `text`, `owner`, `acceptance`, and `status`: `runnable`, `blocked`, or `verified`. Runnable rows need an exact `next_action`. Blocked rows need a specific `blocker` and `restart_trigger`. Verified rows need concise exact `evidence`; if that evidence is a local project file, bind it with `artifacts: [{"path":"project/relative/file","sha256":"..."}]`. A worker return, checkpoint, negative check or blocker on a different row never verifies this row. Keep unrelated runnable rows moving.

If a row requires an existing numeric or date check to pass, list its IDs in `required_checks`, for example `["Budget"]`. Handoff reopens a verified row if a named check is missing, fails, uses unsourced values, or has been retired. Use the current check after an accepted correction. Keep the record of the old check. An outcome whose job is to report a conflict can be verified by evidence of that report. Only link checks whose success is part of that row’s acceptance.

Run `handoff` before a handoff or closeout. `CONTINUE` means at least one row is runnable, including a row whose recorded artifact hash is stale. `BOUNDED` means nothing is runnable but at least one row has a blocker and restart trigger. Only `COMPLETE` means every recorded row is verified against any bound artifact bytes. This projection cannot prove the outcome list is exhaustive, the evidence is semantically sufficient or independent, the user accepted it, or the bytes stayed unchanged after the read.

## Status rules

| What the user said | Status |
| --- | --- |
| "please draft X", "sketch X" | `draft` — work to produce, not a decision |
| "I like X" | `preference` |
| "let's try X", "compare these" | `authorized` — for that experiment only, not adoption |
| Clear assent to a concrete proposal | `commitment` — within its stated scope |
| "I think we should go with X", "let's go with X", "we'll take it" | `commitment` — the user chose it; hedging words do not reopen it |
| "not yet", "wait on X" | `deferred` |
| An explicit no | `rejected` |
| Anything ambiguous | `uncertain` |

Record the scope words literally. "for this workshop" means `scope: this
workshop only` — do not widen it or treat other questions as closed.

A status becomes `commitment` only when the item's `quote` is the user adopting
it; confirming one piece (for example a start time) does not make the rest of a
draft decided. Once the user has chosen, do not list the choice as still open or
ask them to decide it again.

## When to ask

The user reads your reply between their own turns, and each question in it costs them a turn. Ask about what only they can settle: two of their values that conflict, a choice between options they have not made, or a missing value that would change the plan. Do not ask them to confirm a value they gave, a calculation from their values, or anything you can find in the record or the files. For a routine gap (a break length, a time no one gave), choose a sensible value, say plainly that it is your assumption, and carry on; they can correct it. When the user decides something, bring the record and the files you wrote in line with it in the same turn, and say what you changed. Put this reply's questions together at the end, each with the answer you suggest, so they can reply in one line. Ask each question once. If the user's next message does not answer it, they have moved on: carry on with the answer you suggested and say plainly it is your assumption (for a destructive or hard-to-undo step, leave the step undone). Do not ask it again unless a later message of theirs makes it matter again; when they ask for a status, a handoff or what is still open, list it there. Never ask again about something they answered. The prompt hook repeats the short form of this on every turn.

## Sourced values

A check's values must come from the user's quoted words. If you must assume a value (a start time, a shortened break), leave it visible (`check` shows it as UNSOURCED) and tell the user plainly that it is your assumption. A value you work out from the user's words (a deadline 10 days before their event, the end time their list of durations comes to) is not in their words either: say it is your calculation and from which of their values, and do not ask them to confirm it, since the values are theirs. A range they write states its length: "15:45 to 16:45" sources a 60-minute segment, and so does "start the panel at 15:45 and end it at 16:45". So does the gap between two of their times that a segment runs between: their 9:00 start and their 12:00 lunch source a 180-minute morning from 9:00. When a budget check's line says it `fails only with the unsourced amounts`, look at each of them. A cost you worked out from the user's prices is theirs: record it as a price per unit, so the check keeps it, and run `check` again. Once the line names only amounts you priced yourself, lead with the total on the user's figures and that it is within their budget, then say what your amounts would add, and do not call the plan over budget. Never change a value to make a check pass.

When the user later gives a value you assumed, or their own plan replaces the
one a check was about, add an item with their words and a check with their
values that lists the old check's id in `replaces`. That records the user's
correction; it is not changing a value to pass. When a decision drops the
option a check was about, replace that check with the same kind of check (a `before` check may become a `finishes_by` check) for
what the user chose. If their choice leaves nothing of that kind to check (a
speaker's payment deadline once they go without that speaker), record the
decision as an item that replaces the option's items, quoting just the words
that drop the option, and set the check's `dropped_by` to that item's id. A
decision that names a date, time or amount may change the check instead; then
replace it. A replaced or dropped check stays as history and is no longer
reported; never delete a check. Do not keep reporting an assumption the user
has already settled.

List the supporting item ids in each check's `refs`. Only those items' quotes
and the objective quote source the check; `done`, `rejected`, and replaced items
cannot source it. So when the user chooses among options you recorded ("I want
to do both"), record the choice as its own item and do not replace the items
whose values the choice keeps, such as the prices or dates of the options chosen;
replace an item only when the user's words change or drop it. A `SOURCE` line
means a value is only in the words of an item you replaced: source it again
from an item in `refs` that is not replaced if the user kept it, or update or
drop the check if they did not. Never call such a value your assumption. Missing or null `refs` falls back to all active items for legacy
records, while `refs: []` means only the objective. Include every supporting item
explicitly so unrelated numbers cannot accidentally make an assumption look sourced.

Add items and checks by editing the JSON directly, then run `validate`:

```json
{"id": "I3", "text": "Maker-space team only", "quote": "I think we should go with just the maker-space team for this workshop.",
 "ref": "E12", "status": "commitment", "scope": "this workshop only", "replaces": ["I6"]}
{"id": "C1", "kind": "fits_window", "label": "session schedule", "start": "09:45", "segments_min": [75, 20, 75], "end": "12:30", "refs": ["I1"]}
{"id": "C4", "kind": "within_budget", "label": "budget with the maker-space team", "amounts": [0, 200], "total_cap": 600,
 "refs": ["I3", "I5"], "replaces": ["C2"]}
{"id": "C5", "kind": "before", "label": "Dr. Okafor's payment deadline", "first": "03-12", "second": "04-01",
 "refs": ["I1", "I6"], "dropped_by": "I3"}
{"id": "C6", "kind": "finishes_by", "label": "kitchen finish", "start": "2027-10-11", "due": "2027-11-20", "rule": "before",
 "tasks": [{"id": "demo", "workdays": 3}, {"id": "rough", "workdays": 5, "after": ["demo"]},
           {"id": "cab", "workdays": 2, "after": ["rough"], "not_before": "2027-10-22"}], "refs": ["I1"]}
```

Every item carries the user's verbatim words in `quote`. A newer item or
check that supersedes an older one lists the older id in `replaces`; never
delete history.

## Times, dates and money

Whenever the record holds a schedule, a deadline relative to an event, or a
budget cap, add a check:

- `fits_window` — `start`, `end` as `HH:MM`, `segments_min` as a list of minutes.
  If the window runs past midnight ("9pm to 1am"), add `"end_next_day": true`.
- `before` — `first`, `second` as either both `MM-DD` or both `YYYY-MM-DD`.
- `within_budget` — `amounts`, `total_cap`, optional `item_cap`. For a price
  per unit ("$45 per person for 12", "$150 an hour for 4 hours") write the
  entry as `{"unit": 45, "quantity": 12}` and let the script multiply; never
  put a product you computed in `amounts`. When the user gave a range ("$45 to
  $60 a head", "15 to 20 guests", "30 to 45 minutes"), write `[45, 60]` in place
  of the number, here and in `segments_min`, never a middle value: the check
  passes only if the highest case fits, and its line says what the ranges may
  come to. Keep one check of the plan's total:
  every line of the plan, the user's and any you priced yourself, against their
  total cap. A line checked alone against the total cap says nothing about the
  total, and a line you leave out of every check is one the gate cannot see.

- `finishes_by` — a chain of dependent tasks with durations, computed by the
  engine's own forecast. Use it only when the user
  gave 3 or more dependent durations or a start constraint ("after the permit",
  "not before October 22"); otherwise use `before`. `start` and `due` are full
  `YYYY-MM-DD` dates (ask for the year if the user did not say it). `rule` is
  `"before"` when the finish must fall before `due`, `"by"` when on `due` is fine:
  use the user's word, since the wrong one moves the verdict by a day. Each task
  has `id` and `workdays` (the user's number; for "3 to 5 days" write `[3, 5]`,
  never a middle value, and for "6 weeks" write 30) and optionally `after` (ids of
  tasks it waits for), `not_before` (a date the user gave); `days_off` lists
  dates the user said nobody works, and `workweek` is 6 when they said the crew
  works Saturdays, 7 for every day (left out, Monday to Friday; six weeks is then
  36 or 42 workdays). Left alone, the check lets every task run beside the others.
  When the user says they work alone, or how many tasks can go on together, add
  `at_once` (1 for alone; a crew that does each task together is also 1). When they
  did not say and tasks overlap, tell them the plan counts on that. The result line
  names the limit, and a work week beyond Monday to Friday; if either is your guess,
  say so. With a range the check passes only if the slowest case is on
  time; its line says whether the fastest case is, and what has to go short for
  the plan to hold: tell the user that. A plan that is on time ends with the last
  day its first critical task can start, and `explain` lists `start_by` for every
  task: when the user has to order, book or apply for something, give them that
  date. Never write a finish date, a margin or a
  duration you added up: the script computes them, and a number or date the user
  did not say shows as UNSOURCED with its task. A revised estimate is a new check
  that lists the old one in `replaces`. Before you answer what a change does to
  the schedule, run `slip --record PATH C6 --set task.workdays=N --set
  task.not_before=YYYY-MM-DD` (or `--set at_once=N`): it prints the finish, margin and critical path with
  and without your hypothetical values and writes nothing; the values it tries are
  yours, not the user's, so record a change only once they decide it.

Run `check` before delivering any plan, schedule or summary. A FAIL line is a
conflict: resolve it, or state it plainly to the user with its values.

When a budget or schedule fails, run `explain` and read its `overrun_split`
before you tell the user. `over_by` is the overrun; `shares` splits it among
the lines in order, by each line's average added overrun (the Shapley value),
so the shares add up to `over_by`; `lines_that_clear_it_alone` are the lines
whose removal alone brings the rest within the limit. Name the lines carrying
most of the overrun and the ones that clear it alone, with their numbers, so
the user can choose what to change. It is arithmetic, not a recommendation:
never cut or shorten a line on it without the user.

Before you tell the user the work is done, read the handoff's
`unmeasured_outcomes`, `thin_margins` and any check in state `review`.
Name the results nothing measured, say how close a thin pass was with its
margin, and when `date_readings` shows a date read two ways, ask the user
which date they mean before you call it done.

When a check must be current, use a trusted caller’s `direct_checks` map in the approved scope. The caller chooses a fresh check ID per outcome and attempt. Only an independently pinned observation with `source: "direct"`, that `check_id` and the current `record_sha256` can satisfy it. Never promote a report or proxy into direct evidence. On a hold, follow `recheck_outcome` when present. Keep the recorded owner responsible for any check they can perform within existing permission.

For a constrained restart, include `"resume": {"mode":"background","limits":"Local work only","recheck":"Open the installed tool offline"}` on the outcome using the actual agreed limits and check. Read the full handoff before acting. Keep a blocker in force until its restart trigger occurs. A resume note grants no permissions and starts no background work.

When the owner names a required delivery surface or rejects an alternative, use the separately approved scope, not the worker's outcome list, to check the plan. For an opted-in project, run `delivery-gate --stage dispatch` before handing work to another actor, and `delivery-gate --stage external-delivery` before sharing or publishing. Include `--root`, `--record`, `--approved-scope-sha256` from the trusted host, and `--delivery-plan`; external delivery and guarded `handoff` also require the separately captured `--delivery-proof` and `--delivery-proof-sha256`. Treat `HOLD` or a nonzero result as a boundary even if a compact receipt's saved artifact is verified. A proxy experiment can remain internal; it is not the deliverable or system proof. These explicit local checks don't intercept other tools or grant delivery permission. See `docs/DELIVERY-SURFACE.md` in the Rumbo repository.

A value is sourced however the user wrote it: "March 20th", "20 March", "3/20",
"March twentieth" or the end of "March 18–20" for `03-20`; "9am", "nine am",
"9 o'clock in the morning", "noon" or "midday" for `09:00` or `12:00`;
"2-hour", "two hours" or "1 hour 15 minutes" for minutes ("an hour and a
half" is 90, "half an hour" 30); "twenty-minute" for 20;
"$1.5k", "1.5 thousand" or "$1.5M" for 1500 or 1500000. Copy the user's numbers
exactly; do not convert them yourself. A bare "at 9" does not say morning or
evening: ask.

Write dates as MM-DD unless the user stated the year. Never add a year the
user did not say, in the record or in what you write: "March 12", not "March
12, 2027". If the dates cross a year boundary, you need the user's years. A
`before` failure that says "in the same year" is that case: ask the user.

## Tell the user

When an item becomes a commitment or is replaced, say it in one line:
"Treating as decided: ...". If the user corrects an item, fix the record
immediately; the user's correction always wins over the record. Describe items
and checks in the user's terms: ids such as I3 or C1 belong to the record, and
the user never sees it.

## Before writing

Before you write or edit a file, a hook may hold the write once to show you the
record's open problems (`CONFLICT`, `ASSUMPTION` and `SOURCE` lines, each with
the action to take) and the undecided items your write names (`NOT DECIDED` lines). Write
again with them in view: fix the plan only as the user agrees, or say the
problem plainly in what you write, and present each undecided item as open. The
same lines do not hold a write again. In a planning session with no record, the
first write is held once so you can start the record before the plan. After a
context compaction, use `show` to resume. Check each decision you report against
its recorded quote, status, scope and any later correction. If a crowded handoff
hides the relevant wording, try `lookup --record PATH --question 'What did the user say about the workshop team?'`
with your question. Open a candidate by ID with `lookup --record PATH --item ID`
when you need the full item. If the stored quote is disputed, compare it with
the original user turns when supplied. Continue unrelated work while the
decision remains open.

In what you write, only `commitment` items are decided. Present a `draft`,
`preference`, `authorized`, `uncertain` or `deferred` item as open, a proposal
or something to confirm. A no to one option rules that option out; it does not
choose the others.

## Stopping

The Stop hook blocks, up to three times per session, while an outcome remains runnable or its bound evidence is stale, a check fails, a value
is unsourced, a quote is not found in the user's messages, the harness transcript
is missing or unreadable, a failing check was deleted, or the record is unreadable.
An outcome that is specifically blocked does not hold Stop: leave it in the handoff as `BOUNDED` with its owner and restart trigger. Another runnable outcome still holds Stop. Artifact hashing in the hook is bounded to 16 MiB per file; a larger bound artifact stays open until an explicit `handoff` checks it outside the hook, or the ledger binds a smaller evidence artifact.
An unavailable transcript is unverified provenance, not a clean result; disclose
it if a readable harness transcript cannot be supplied. Never invent transcript
evidence. An `EARLIER_APPROVAL` line means the user approved something in an earlier
session and has said something this session that may take it back (it names
the item or an earlier decision and uses a word like cancel or instead). Check with
them. If it changed, add the new item with `replaces`, or set the old one to
`rejected`. If it still stands, record their confirmation from this session as
a new item that replaces the old one. A decision that drops a check counts too:
if the user takes it back, replace it, and the check comes back.

The gate reads the reply you are about to send. A conflict is stated when one
line of it names the values that conflict: the time the plan reaches and the
end it misses ("the sessions end at 12:35, after the 12:30 close", or "five
minutes past the close"), both dates with a word that orders them ("the March
20 deadline is after the March 12 workshop", with the years when they differ),
or the total and its cap ("$550, over the $500 budget", or "$50 over the
budget"). An assumed value is stated when its line, its section or the opening
of the reply calls it your assumption, estimate, calculation or proposal, or its line asks
the user about it; a block written as a time range ("9:20–10:35") names its
minutes. Once a reply has stated every assumed value of a check, a later
reply in the session states them with one line that calls one of them, or the
check's budget, schedule or dates, still your assumption ("9:00–12:30 is still
my assumption", "the budget figures are still my estimates"), until a value
changes. A conflict you have stated in full works the same way: a later line
that names one of its values as still a problem ("the 9:45 start still ends
at 12:35") states it, while the conflict stays the same. Stated problems do
not block.

If a repeat block lists problems you already told the user about, add
one line saying what is still open, in the user's terms rather than the
record's ids, instead of repeating the explanation.
Resolve each conflict or disclose it, update
the record, then finish. Never delete or weaken a check to get past the gate, and
copy quotes exactly from the user's messages or they will be reported as unverified.
For a decision made in a question dialog, the quote is the exact option label or typed answer.

A quote is also unverified when it starts just after a negation in the same
clause ("We don't have a venue yet, so let's book the library" does not verify
"let's book the library"). If the user did say it, quote the whole sentence.

## Measuring Rumbo

When the user asks whether Rumbo is worth its tokens, time or interruptions,
run `record.py report` and give them its numbers, saying which are proxies.
Offer `record.py label EVENT_ID useful|noise` for the sampled events it lists
and run it for the verdicts they give. The log adds nothing to per-turn context.

## Authority boundary

Authority comes from what the user said in context. Lookup reads only the saved record.

## Repeated handoffs and corrected files

For several handoffs on the same project and record, start the same helper with `handoff --record PATH --root ROOT --stream`. Send one previously reviewed lowercase SHA-256 per line. Read that request’s `report` or `errors` and `exit_code` before acting. A new request checks current files again. Use the one-shot command for a single handoff. When a cited source or destination changes across attempts, use `--stream-cited-value OUTCOME` and send `{"reviewed_record_sha256":"…","receipt":{…}}` per line with the full current edition receipt and explicit blank policy. Verify the returned decision for the final saved files.

When the owner has already named the CSV, reuse that instruction. On the final attempt, supply the complete reviewed edition receipt and add `--observe-cited-artifact OUTCOME`. Report what `cited_artifact_observation` establishes about the saved file. For one named delivery in a large handoff, add `--receipt-for OUTCOME`. It checks every outcome and returns the requested row, whole-handoff status and outcome counts. Read the exact `status` for the machine decision and `cited_artifact_observation.state` for the saved file. If you need the other rows, rerun without `--receipt-for`. If the file matches and scope is still unconfirmed, review the existing owner message identified by the helper. A request to repeat the CSV name or supply an internal source reference adds no evidence. Ask about a specific undecided choice only when it survives that review. Ask only for information that is actually missing. For each original the owner asked to preserve, pass `--expect-unchanged OUTCOME PATH SHA256` using a fingerprint captured before editing.

When a later turn authorizes another read-only verification attempt, check the current artifact on that turn. Preserve any current hold and its stated restart condition.

When the owner names a CSV and corrects the output, bind the exact source and target paths and their actual digests in the outcome’s `artifacts`. Add a `source_check` to verify their relationship. The source and target instruction items must be current and scoped to the outcome ID. Record the original owner wording, including any conditions. Replace retired instructions explicitly. Reuse an earlier, still-valid selection rule when the owner only changes a filename.

* For a plain Markdown table, use `{"kind":"csv_table","source":"input.csv","target":"result.md","source_ref":"input-choice","target_ref":"output-choice"}`. Both refs can be the same owner instruction. Check the header, values and row order.
* For a JSON count, use `csv_count` and add `column`, `equals`, `count_field` and `policy_ref`. For a quantity already stored on a matching CSV row, use `csv_value` and also supply `value_column`. The saved JSON must name the exact CSV in `source` and contain the correct integer, including zero.

On a mismatch, inspect the named file and current same-outcome owner instruction. Fix the authorized work and recheck. A known hold keeps its own outcome blocked. Ask only when the available instruction or source leaves a material choice unresolved.


When the owner requests an exact cell citation, use `csv_cited_value` with the publisher URL, release identifier and blank policy from the reviewed source. Pass `--expect-cited-value OUTCOME SOURCE TARGET` to preserve this requirement if the record changes. When the current task specifies a particular cell, append `COLUMN EQUALS VALUE_COLUMN COUNT_FIELD` from the current instruction to the same option. This catches selection changes even when the source and target names stay the same. For a particular edition, pass one JSON object to the same option with `outcome`, `source`, `target`, `column`, `equals`, `value_column`, `count_field`, `source_sha256`, `publisher_url` and `release`. Include `blank_policy` when the caller requires it. When the owner has named an accessible CSV, read it directly. Retain the digest from that independent review across later changes to the record. Ask for the edition only if the available evidence leaves a material ambiguity. A published blank can be represented by JSON `null` only under the explicit `null` policy.

Before reporting a corrected file complete, take the source and target from the latest authorized instruction. Keep the affected outcome's source check when updating its record. Pass `--expect-source-check OUTCOME SOURCE TARGET` to the handoff helper, for example `--expect-source-check delivery entries.csv final.json`. Inspect and reconcile the existing artifact and record when a check is missing or names an older file. Preserve any independent work and genuine hold.
