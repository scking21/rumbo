# December 15: a write is held only for the undecided items it names (Claude adapter 0.3.66)

In real use on the owner's machine, 13 of the 15 holds and blocks Rumbo raised between November 15 and December 13 were noise. A private replay harness now reruns each saved intervention against any build of `record.py`; on 0.3.65 it reproduces 20 of the 36 events exactly. Three causes were still live on 0.3.65, and this release removes each at its source.

| Cause on 0.3.65 | Change in 0.3.66 |
|---|---|
| The planning count read the whole prompt hook text, so dates in task notifications, shell output, subagent hand-backs and scratch-workspace paths made coding sessions count as planning and drew the no-record Stop block | A prompt counts as planning by its typed words only: closed blocks the app, a task, a subagent, another session or the shell wrote are dropped wherever they sit, and a session brief counts for nothing; a slash command's arguments and pasted text still count |
| A session started from another session opens with a brief that session's agent wrote ("Background (from the session that started this one): ..."). It has no origin, so it was read as the user's words, and its wording drew `EARLIER_APPROVAL` blocks | A turn the app marks `turnOrigin` `host_synthetic` is not the user's, and neither is a brief without an origin in older transcripts |
| The `NOT DECIDED` hold listed every undecided item before any write, so it held worklog, code, changelog and CSV writes that named nothing of them | With the write's text, the hold lists only the undecided items the text is about: it names the item's id, carries one of its amounts, dates or clock times, or two of its words in a row. Items a write is not about stay unshown for a later write |

## Replay of the saved interventions (0.3.65 → 0.3.66)

- Removed: 10 of the 16 Stop blocks, in 9 sessions: 2 no-record blocks drawn by dates in notifications, shell output and scratch paths; 4 no-record blocks on sessions with no planning in them (scratch sessions, coding, reading a handoff); 3 `EARLIER_APPROVAL` blocks on session briefs, in 2 sessions; and the useful block below. Also 8 of the 10 `NOT DECIDED` holds, on writes that named nothing of the item, including both real ones.
- Kept: every check, provenance and objective-only block in the eval sessions, one real no-record block where the user had typed a date twice, and the two holds on release checklists that stated the uncertain release dates as decided.
- Lost: one real no-record block that had led to a record the owner still uses. Its second planning count came from a date inside a task notification, not from anything the user typed; with 0.3.66 that session gets the prompt-time nudge but no Stop block.
- Four of the removed holds were in eval sessions labeled useful as a whole; each held an edit to code or a changelog that named nothing of the undecided item ("colored output deferred").

On the owner's real writes in this project (249 writes in 19 sessions), the hold would now fire in 3 sessions instead of at the first write of every session, each time on a note about the undecided item's subject.

## Limits

The relevance test is lexical. A write that states an undecided item as decided in other words ("the hall" for "the community center") is no longer held; the prompt hook still lists every undecided item each turn, and the Stop gate is unchanged. The replay cases hold private transcript text and are not in this repository.
