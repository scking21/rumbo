# 0.3.73 · Rumbo on cloud computers

Claude Code plugin 0.3.73, built on 0.3.72. Guide: [Run Rumbo on a cloud computer](CLOUD.md).

Before: a cloud session started with no decision record, because `.rumbo/` is ignored by git, and nothing said so. Codex Cloud found no Rumbo at all: the repository had no `.agents/skills` entry, and plugin hooks do not run there. The local Codex package answers `ENGINE_MISSING` to a `finishes_by` check, because it keeps the schedule engine in another folder.

After:

- `.agents/skills/rumbo` is a skill that needs only Python and a shell. `cloud/setup.sh` installs it for a computer's user or into a repository, with the schedule engine where `record.py` looks for it.
- `carry` and `resume` move a record between computers and join the changes made on both (`rumbo/scripts/join.py`).
- `finish` checks a reply for unstated conflicts and assumptions without the Stop hook. `doctor` says what works on this computer and what to run.
- In a Claude Code cloud session with no record, a `SessionStart` hook says how to bring one over. It prints nothing anywhere else.
- The Stop gate accepts quotes that arrived in a capsule, since this session's transcript never held them. Quotes added afterwards are still checked, and a quote this computer never verified stays unverified after a round trip.

`show` no longer waits when stdin is open and empty. The prompt hook sends its input there, but an agent that runs `show` in its own shell sends nothing; in a live run on this version the command hung until the shell gave up after two minutes. It now goes on after two seconds. A reply that says "1 workday late" beside both dates now states a schedule conflict, as "1 day" already did.

The join guesses nothing from what rows say. An earlier draft matched rows by their words and asked an old copy what had changed; a rename followed by a reword sent changes to the wrong decision, and a status set back to an earlier value was lost. Now each row carries the name it was born with and each value the name of the edit that wrote it. A side that had seen the other's edit and holds another value changed it later, so it wins; when neither had, both changed it, and a rule or the user settles it. Edits are named after what they led to, so a cloned computer that makes the same change makes the same edit, and no computer needs an identity.

The join is symmetric (either computer first gives the same record) and idempotent. It loses no quote, keeps every link pointing at the decision it named, and turns a status in doubt into `uncertain` rather than picking one. The tests check this on 300 generated pairs, and on 450 generated histories of two and four computers that every decision ends as its maker left it.

Limits: the digest catches damage, not a forged capsule. The same decision recorded separately on two computers becomes one only when every value is equal. Without `.rumbo/shared.json`, a record here joins as one that never met the other: equal rows become one, and rows that differ are both kept, with a `REVIEW` line when only their status differs. A change made and undone between two capsules counts as no change. A capsule carries the whole record. The local Codex package's engine path is not changed here.

Tests: `rumbo/tests/test_join.py`, `rumbo/tests/test_cloud.py`.
