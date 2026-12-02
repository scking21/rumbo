# Who owns the next action?

A user may describe an action in the first person, quote a coworker's request or offer an invitation. A successor reading only a handoff has to decide which of those actions to take. This experiment pairs a strong ordinary handoff prompt with the same prompt plus one sentence asking the writer to check the actor and any trigger. Both writers and successors produce their own prose.

The [earlier closed-menu experiment](../../intent-twenty/continuation/handoff/REPORT.md) found one handoff assigning the successor transcription work that the user had already taken on. Both successor arms answered the separate menu question correctly. Here, the successor's own plan is the primary outcome.

The [cohort report](REPORT.md) gives the open-ended outcomes, exact disputed case and limitations.

## Evidence and replay

The [prospective protocol](design/PROTOCOL.md) defines eligibility, outcomes, adjudication and the comparison rule. The [frozen case bank](design/cases.json) contains all user messages and the author's coding key. Readers saw only their own [stage packets](evidence/packets). The [prompt text](design/prompts.json), [allocation](design/allocation.json) and [design checksums](design/freeze.json) preserve the exact comparison. The [transport ledger](evidence/transport.jsonl) records UTC observations of recruitment and first captures. The study coordinator authored the source material and isolated the reader sessions by instructions and fresh conversation contexts. All sessions shared the underlying filesystem.

From this directory, run the following with Python 3.9 or newer after cohort closure.

```sh
python run.py replay
```

Replay verifies the design freeze, regenerates every packet from source data or prior-stage responses, checks each judge's eligibility and all original IDs, and compares regenerated case notes, counts and transitions with the archived records. It scores the preserved first responses. Re-running a generative session could produce a different response.
