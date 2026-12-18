# 0.3.72 · A local log of what the hooks did, and a report on it

Claude Code plugin 0.3.72, built on 0.3.71.

Before: Rumbo could not see its own hooks. In the desktop app a hook's summary is redacted and a silent run leaves no trace. A hand scan of 358 real transcripts found 2 useful and 13 noise among the holds and blocks it could attribute, and answering "is Rumbo worth it" took that scan again.

After:

- Each `show`, `pre-write`, `stop-gate` and `check` run appends one line to a local log: the hook, what it did, milliseconds, bytes printed, and hashes. The next run of the same session adds how an earlier hold or block turned out. A held write followed by the same text to the same file is `rewrote_same`, by different text `rewrote_changed`, by another file `wrote_elsewhere`. A block followed by a changed record is `record_changed`, by a reply that states the problem `reply_named`, otherwise `no_change`. Events with no follow-up are left out of every share.
- `record.py report [--days N] [--json]` prints runs, median and p95 time, bytes printed (about tokens, inferred), the shares above, blocks repeated within 60 seconds, show injections per session and how many left the record unchanged, checks run, and up to five noise signals with up to five event ids each. It produces no score and no threshold.
- `record.py label EVENT_ID useful|noise` records a verdict. The report then says how often its proxies agree with the verdicts. Until someone labels events, the shares are proxies and not verdicts.
- Nothing is added to per-turn context. The log holds hashes, counts, codes and times and no prompt, reply, item text, path or file content. It is local, mode 0600, rotated at 1 MB, pruned at 90 days, and off with `RUMBO_LOG=0`. See [PRIVACY.md](../PRIVACY.md).

Measured, 40 interleaved runs each through `hook.py` with a warm bytecode cache: the log adds a median of 1.0 ms to `show`, 0.6 ms to `pre-write` and 1.0 ms to `stop-gate` (80.3, 73.1 and 77.7 ms with it off). Hook output was byte-identical with the log on and off across the test sequence, and a logging failure (unwritable or symlinked directory, corrupt pending file) leaves stdout, stderr and the exit code unchanged.

Inferred, not measured: that a changed write after a hold was caused by the hold, and that `no_change` after a block means the block was wasted. A reply can legitimately need no record. That is why `label` exists.

Limits: the log is per machine. Pruning happens when the file rotates, so a quiet machine keeps older events in the current file until `report --days` filters them. The log is `~/.rumbo/log` for the hooks and for `report` alike (or `RUMBO_LOG_DIR`); `CLAUDE_PLUGIN_DATA` is not used because the agent's own `report` run does not receive it. A run with `RUMBO_STATE_DIR` and no `RUMBO_LOG_DIR` does not log, which keeps sandboxed and test runs out of the real log. Hashes are unsalted, so a guessable file name or short text can be confirmed by hashing guesses. Lines of another version or shape are skipped by `report`. Two hook runs of one session wait for each other on the pending file, so a hold gets one outcome.

Tests: `rumbo/tests/test_activity_log.py`.
