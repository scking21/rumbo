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

The join is a three-way merge over rows. Its base is the last copy both computers held; when copies crossed there are several, and the base is their own join, found the same way. It is symmetric (either computer first gives the same record) and idempotent. It loses no quote, keeps every link pointing at the decision it named, and turns a status disagreement into `uncertain` rather than picking one. The tests check each of these on 300 generated pairs, and that no change lands on another decision in 450 generated histories of two and four computers.

Limits: the digest catches damage, not a forged capsule. A decision set back to an earlier status while another computer works can come back `uncertain`. The same words recorded separately on two computers become one item when their texts and scopes match, and stay two when they do not. A capsule carries the whole record; one with 31 items came to about 8 KB. The local Codex package's engine path is not changed here.

Tests: `rumbo/tests/test_join.py`, `rumbo/tests/test_cloud.py`.
