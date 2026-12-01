# Open-parameter record edits after clarification

This exploratory transfer test follows a 24-case forced-choice study in which both policies reached the exact-answer ceiling. Here readers can write any typed field value. A user's reply can reject both offered choices, assign the same name to a different role, change a replacement into an insertion, accept an ordinary request, or withdraw part or all of it. Every reader acts on a working simulated records desk and checks the stored result.

[Observed results](RESULTS.md) · [Registered protocol](PROTOCOL.md) · [First envelopes, later readbacks and case-level scores](results.json) · [Frozen allocation](freeze/allocation.json) · [Source cases and answer keys](freeze/key.json)

## Replay

Python 3.9 or later with the standard library and SQLite is sufficient. From this directory, run the following commands.

```sh
sha256sum -c SHA256SUMS
python3 -B selftest.py
python3 -B replay.py
```

The first command checks every published file against the package manifest. Python independently verifies the frozen files, reconstructs the six packets from the original case files and seed, compares each original database with its JSON receipt, replays all logged writes and readbacks in a fresh in-memory store, and recomputes every row of the scorecard. The printed object gives exact first-response counts, each out of 16. The stored reader decisions can be replayed offline. Recollecting independent model decisions requires new model sessions.

## What the artifact contains

- [The case authors' two independent source files](authors/) retain their original keys, explanations and wordings. [Reader provenance](PROVENANCE.md) records author and reader assignments, task isolation, and collection incidents.
- [The registered rules](PROTOCOL.md), [common reader instruction](READER.md), exact three arm prompts, frozen opaque per-reader packets and key are covered by [the pre-reader manifest](freeze/FROZEN.sha256). [The registration timestamp](freeze/registration.json) records the freeze.
- [The shared desk](desk.py) commits the first envelope to SQLite. Its identifier, six editable fields, ordered array and atomically enforced types make both missing obligations and collateral edits observable. [The native evidence directories](evidence/) contain the original SQLite stores and lossless JSON exports. Each receipt includes the literal user-facing reply, write, UTC timestamp and subsequent readback.
- [The scorer](replay.py) reports typed patch, later state, collateral writes, protected fields, unresolved responses, controls and paired outcomes. The deterministic reference policies have synthetic state transitions. All three model conditions have real simulated tool commits and readbacks.
- [The registrar](register.py) regenerates frozen keys and packets with `python3 -B register.py /path/to/empty/directory`. [The contract checks](selftest.py) exercise invalid-type rejection, repeated submissions, protected fields, same-value extra writes, and missing readbacks.

All people, organizations and records in the cases are fictional. This artifact supports the research in draft #84.
