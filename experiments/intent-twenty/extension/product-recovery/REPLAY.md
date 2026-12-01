# Replay or try the source-quote lookup

Use Python 3.12, Git, and a local Rumbo clone containing commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. All paths below assume this artifact is the current directory. A fresh clone can be prepared with the following commands.

```sh
git clone https://github.com/scking21/rumbo.git /tmp/rumbo-source-quote-main
git -C /tmp/rumbo-source-quote-main rev-parse '33e4da4068c4a71cf58c879240cd188bbf48e7ea^{commit}'
export RUMBO_RESEARCH_REPO=/tmp/rumbo-source-quote-main
```

The demonstration command exports the pinned commit into a temporary directory, applies the requested research patch, builds the local package when Codex is selected, and calls the real helper. The first case has two surviving replacements for the same original instruction. The second asks for a time of day when the record supplies only the day.

```sh
python3 try_lookup.py --repo "$RUMBO_RESEARCH_REPO" --surface Codex --variant v2 --demo quill
python3 try_lookup.py --repo "$RUMBO_RESEARCH_REPO" --surface Claude --variant v2 --demo r18
python3 try_lookup.py --repo "$RUMBO_RESEARCH_REPO" --surface Codex --variant stock --demo quill
```

For an existing local record, provide a subject phrase, an optional exact project scope, and an explicit source export with one JSON object per physical line. Each source row can have `user`, `assistant`, `system`, or `tool` as its role and a string `content`. Only whole-turn equality with a user row can corroborate a recorded quote. The lookup performs no session discovery. Omitting the source file leaves positive record matches unverified.

```json
{"role":"user","content":"Put the folding chairs in the north hall."}
{"role":"assistant","content":"I recorded the room assignment."}
```

```sh
python3 try_lookup.py --repo "$RUMBO_RESEARCH_REPO" --surface Codex --variant v2 \
  --record /path/to/project/.rumbo/record.json --source-turns /path/to/turns.jsonl \
  --question "Where do the folding chairs go?" --focus "folding chairs" --scope "hall setup"
```

The underlying normal entry point is `record.py lookup` on the Claude side and the release packager's `rumbo/scripts/commitments.py lookup` on the Codex side. The optional flags are `--focus`, `--scope`, and `--source-turns`. A compact response can return an exact `--item` pointer for a long quote. Increase `--max-chars` or use the ordinary exact lookup for its identifier. Stored status, scope and ancestry remain properties of the agent-written record. The line references point into the caller's supplied export.

## Reproduce both evaluations

The commands below preserve the supplied evidence and write fresh observations into a temporary output directory. Each full run launches hundreds of isolated CLI subprocesses. Timing changes with CPU load. Packet contents and scoring are deterministic for the frozen inputs.

```sh
export RUMBO_REPLAY_OUT="$(mktemp -d)"
sha256sum -c FREEZE.sha256
(cd holdout && sha256sum -c SHA256SUMS)
(cd followup && sha256sum -c FREEZE.sha256)
(cd followup/holdout && sha256sum -c SHA256SUMS)

python3 replay.py --repo "$RUMBO_RESEARCH_REPO" --data holdout --out "$RUMBO_REPLAY_OUT/first"
python3 verify.py --data holdout --evidence "$RUMBO_REPLAY_OUT/first" --out "$RUMBO_REPLAY_OUT/first-audit.json"
python3 regressions.py --repo "$RUMBO_RESEARCH_REPO" --out "$RUMBO_REPLAY_OUT/v1-regressions.json"
python3 followup/replay_followup.py --repo "$RUMBO_RESEARCH_REPO" --data followup/holdout --out "$RUMBO_REPLAY_OUT/second"
python3 followup/verify_followup.py --evidence "$RUMBO_REPLAY_OUT/second" --out "$RUMBO_REPLAY_OUT/second-audit.json"
python3 followup/upstream.py --repo "$RUMBO_RESEARCH_REPO" --out "$RUMBO_REPLAY_OUT/v2-upstream.json"
```

To independently verify the published second-run receipts, use the packaged directory as shown below.

```sh
python3 followup/verify_followup.py --out "$RUMBO_REPLAY_OUT/published-second-audit.json"
```

`candidate.patch` contains the first revision and `followup/candidate.patch` contains the second. Each is a complete patch against the pinned main commit. Apply one to a disposable source checkout to exercise the flags directly. The experiment did not modify or deploy Rumbo main.
