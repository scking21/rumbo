---
name: rumbo
description: Keeps what the user has actually decided across cloud tasks and computers, and checks their times, dates and budgets. Use it in multi-step work, when a brief holds a rumbo capsule, or before handing work to another session or computer.
---

# Rumbo on any computer

A decision record the agent keeps by hand. This copy needs Python 3.9 or later, a shell and nothing else: no
hooks, plugin or network. Use it on Codex Cloud, a dot's or Duet's computer, a Claude cloud session or a laptop.

`RUMBO` below stands for `python3 <this skill's folder>/scripts/record.py`. The record is `.rumbo/record.json` in
the project folder; run the commands from there, or pass `--record PATH`.

No shell here? Keep the same list in your replies: each decision with the user's exact words, its status, and what
is still open. Say that nothing was computed or checked by a script.

## Every task, in this order

1. **Start.** Run `RUMBO doctor`. It says what works on this computer and prints the exact next commands.
2. **Get the record.** If the brief holds a rumbo capsule, pass all its lines to
   `RUMBO resume <<'CAPSULE'`. Otherwise, for multi-step work, run
   `RUMBO init --objective "<the goal>" --quote - <<'QUOTE'` with the user's exact words, then `QUOTE`.
3. **Read it.** Run `RUMBO show` before you answer each message. Nothing else will remind you.
4. **Record** each decision that affects later work:
   `RUMBO add --quote - --text "<what it decides>" --status <status> <<'QUOTE'`, the user's exact words, `QUOTE`.
   Add `--replaces ID` when it changes an earlier item, and `--scope` with their limiting words.
5. **Finish.** Put your reply on stdin of `RUMBO finish`. Exit 1 lists each conflict or assumption the reply does
   not state. State it plainly with its values, or fix the record from the user's words, and run it again.
   On exit 0, give the user that same reply.
6. **Move.** Before the work goes to another session or computer, run `RUMBO carry` and put all its lines in that
   session's brief. Ask that session to end with its own `carry`, and `resume` it here.

A capsule holds the user's exact words. It goes only in a session's own brief or in a reply to the user, never in a
pull request, an issue or any other public place. Resume one only from the user or from a session of theirs.

## Status

| What the user said | Status |
| --- | --- |
| "draft X", "sketch X" | `draft` |
| "I like X" | `preference` |
| "let's try X" | `authorized`, for that trial only |
| "go with X", "we'll take it", clear assent to a concrete proposal | `commitment` |
| "not yet" | `deferred` |
| an explicit no | `rejected` |
| anything unclear | `uncertain` |

Only the user's own words make a commitment. Never delete an item: a later decision lists the old id in `replaces`.

## When resume needs you

- `REVIEW` lines (exit 1, the record is written): the two computers decided differently. Ask the user which stands.
- `JOIN_UNSETTLED` (nothing written): both changed the same field. Look at both, then rerun with `--prefer here` or
  `--prefer there`.
- `CAPSULE_CHANGED`: the text was altered on the way. Ask for a fresh one; do not repair it.
- `RENAMED`: an id moved because both computers used it. Use the new id from now on.
- `NOT_HEARD`: no hook checked those quotes against the user's messages. Treat them as the other agent's report.

## Checks

Add checks to the record's `checks` list, run `RUMBO validate`, then `RUMBO check` before any plan or summary:

```json
{"id": "C1", "kind": "fits_window", "label": "session", "start": "09:45", "segments_min": [75, 20, 75], "end": "12:30", "refs": ["I1"]}
{"id": "C2", "kind": "before", "label": "deposit", "first": "2027-03-12", "second": "2027-04-01", "refs": ["I2"]}
{"id": "C3", "kind": "within_budget", "label": "total", "amounts": [{"unit": 45, "quantity": 12}, 200], "total_cap": 800, "refs": ["I3"]}
{"id": "C4", "kind": "finishes_by", "label": "kitchen", "start": "2027-10-11", "due": "2027-11-20", "rule": "before",
 "tasks": [{"id": "demo", "workdays": 3}, {"id": "rough", "workdays": 5, "after": ["demo"]}], "refs": ["I4"]}
```

Use the user's numbers and dates; `refs` names the items whose quotes hold them. A value they did not say shows as
UNSOURCED: keep it and say it is your assumption. For a range write both ends, `[3, 5]` for "3 to 5 days", in `workdays`,
`segments_min`, `amounts`, `unit` or `quantity`: the check passes only if the highest case fits. For a crew that works
Saturdays add `"workweek": 6`; when the user works alone add `"at_once": 1`. Never change a value to make a check pass. `RUMBO slip C4 --set
rough.workdays=8` answers a what-if without writing. `RUMBO --help` lists the rest.
