# Recover a check after a lost reply

A check can commit just before the connection drops. Recording it a second time
creates new evidence. If the owner accepted the first evidence in between,
the second recording can reopen that decision and block dependent tasks.

Use a fresh, nonsecret `check_key` for each intended recording. This option first shipped in Python
engine 0.3.10 (CLI and stdio) and local Codex plugin 0.3.29.
On MCP, first confirm that `rumbo_run_checks` advertises the field in
`tools/list`. The Python HTTP and Sites catalogs do not offer this option.

## Choose the operation

| Goal | Action |
| --- | --- |
| See what passed | Read the task's current state and evidence. |
| Recheck without recording | Use `rumbo_verify_checks` where available. Use `preserve_approval` when the owner asked to retain approval. |
| Record new evidence | Run `rumbo_run_checks` with a new key and the current task, contract revision and artifact revision. |
| Recover a missing reply | Read `check_runs` first. Match the project, actor, role, key, task and both revisions. |

## Try it on the quickstart project

After [step 3](QUICKSTART.md#3-claim-the-task-create-its-artifact-and-run-the-check),
repeat only the check with the same actor and key.

```sh
python3 -m rumbo --root "$project_root" --actor quickstart-maker call run_checks \
  --json '{"task_id":"export","contract_revision":1,"artifact_revision":1,"check_key":"header-1"}'
```

The first call appends one event. An identical retry returns that event's
`check_ack.event_id` with `appended` set to `false`. The snapshot still shows
the current status, including a subsequent owner decision, a changed file, or
a task removed from the contract. The historical acknowledgement alone cannot
tell you whether the checks passed. Inspect the latest evidence for the exact
artifact. For a compact MCP acknowledgement, add `"response_mode":"receipt"`.
The `rumbo.check_receipt.v1` response includes the original run identity and
the current ledger head. Follow its `recovery` call for current state.

## When to stop and reconcile

- A key is visible to readers of the project ledger. Use 1–64 ASCII letters,
  digits, dots, underscores or hyphens, starting with a letter or digit.
  Never use a token or secret.
- If the run is absent and the original worker remains connected, that worker
  can repeat the same ordinary keyed request. Concurrent copies append once.
  Reusing the key for another task or revision returns `CHECK_KEY_CONFLICT`.
- A new installed connection receives a new actor. It can look up the old
  worker's event but cannot acknowledge a write under that identity. Starting
  with local plugin 0.3.43, replaying another worker's key for the same task
  and revisions while accepted returns `CHECK_KEY_CONFLICT` without recording.
  If temporary file changes hide approval during the read and the original
  bytes return before recording, the same conflict holds. An actual content
  mismatch still fails the artifact check.
  Read `rumbo_state` and match the original run before relying on it. A missing
  or ambiguous match is not permission to try a different key. If new evidence
  is explicitly requested, use a fresh key (or the protected verification's
  one-use override for an intentional independent recording). This guard does
  not deduplicate across actors or change stable CLI actors' key scopes.
- A one-use approval override stays one-use. Reconcile through state after an
  uncertain result. A key cannot release an approval hold.
- Calls without a key keep their previous behavior. Two successful unkeyed
  recordings produce two events. Never retry an uncertain call by dropping
  the key or generating a replacement.
