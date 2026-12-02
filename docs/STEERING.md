# Inspect an in-progress steering handoff

The local, read-only `rumbo steering --input trace.json` command separates three observations: an update is queued, a continuation consumed the update, and the work in that continuation has verification receipts. Use it to diagnose handoffs without treating an acknowledgment, an older completed run, or a successful sister task as the delivery receipt.

This advisory is inspired by OpenAI’s [mid-turn steering guide](https://developers.openai.com/api/docs/guides/steering) and [WebSocket event contract](https://developers.openai.com/api/reference/resources/responses/websocket-events#response.steer). In that API an acceptance acknowledges queuing; the matching successor’s creation is the transport commit. Queued input is not resent while waiting, and tools already started are not canceled by steering. OpenAI’s [steerability evaluation](https://deploymentsafety.openai.com/gpt-6-2-astra-sol/targeted-cases) tests explicit permissible overrides with tools disabled. Its reported accuracy is not a validation of the command below.

## Input

A trusted controller normalizes evidence for **one project** into a local JSON array. These are Rumbo audit events, not WebSocket messages. The command does not authenticate record producers, interpret update wording, call a provider, or authorize, execute, retry or cancel work. Shell/API tool results or approvals are still controlled by the host and the relevant human/permission gate.

| Event type | Additional fields | Meaning |
| --- | --- | --- |
| `bind` | `scope`, `lane`, `parent` | Start one scope at generation 0. A lane is a unique logical response lineage in this trace, not a WebSocket connection shared by unrelated scopes. |
| `accepted` | `lane`, `parent`, `steer` | Observed queue acknowledgment. Do not consider this scope's work current while a correction is queued. |
| `pending` | `lane`, `parent`, `steer` | Known accepted update still awaiting a continuation. This does not imply that the host should rerun a tool or resend the update. |
| `committed` | `lane`, `parent`, `successor`, ordered `steers` | The source established that the entire known queue in this normalized lane reached this successor. A terminal event alone is not this proof. |
| `failed` | `lane`, `parent`, `steer` | Source confirmed that an accepted update did not commit; the correction is visibly failed and the generation stays unchanged. An unrelated commit does not resolve it.  |
| `resolved` | `lane`, `parent`, `steer`, `evidence` | Trusted controller observed explicit resolution of this failed correction, for example an owner withdrawal. Keep the failure history and bind the source receipt identifier. This event is not permission or itself evidence of a new correction. |
| `disconnect` | `lane` | Loss or uncertainty on this lineage. Timeout/loss is not proof of failure. A matching, independently established continuation accounting for the whole observed queue can reconcile it; never infer one from this report. |
| `started` | `scope`, `action`, integer `generation` | An observed start with a stable action identity. An observed fenced start is retained with `eligible:false`; it and its later finish are evidence of activity but do not count as verified current work. |
| `finished` | `scope`, `action`, integer `generation`, `result` | Observed terminal action receipt: `verified`, `failed` or `unknown`. A late receipt remains historical and is not promoted to the new generation. |

Only use `verified` when the producer has checked the actual result against its acceptance criteria. `current_receipts_verified` summarizes the recorded actions for one current generation (at least one, no observed open action in the scope, no pending steering, unresolved failed correction, or unresolved disconnect); it **does not** prove there were no missing actions, that the update was followed semantically, or that the overall project is complete. A prior-generation or fenced action can still affect the scope after the correction. A verified action started after its finish is required to re-establish current receipts. Unexplained transport or action evidence on a bound lineage sets `incomplete_trace` and fences that lineage; rerun against a complete, corrected evidence stream. Review every diagnosis and failed correction alongside the real Rumbo project handoff. Unsupported/unobserved provider modes do not produce a synthetic commit. In particular OpenAI native steering is not a broadcast to nested agents and is unavailable for conversation-bound or automatic-compaction requests per its event reference.

## Local example

```json
[
  {"type":"bind","scope":"draft","lane":"run-a","parent":"r0"},
  {"type":"accepted","lane":"run-a","parent":"r0","steer":"s1"},
  {"type":"committed","lane":"run-a","parent":"r0","successor":"r1","steers":["s1"]},
  {"type":"started","scope":"draft","action":"rewrite-1","generation":1},
  {"type":"finished","scope":"draft","action":"rewrite-1","generation":1,"result":"verified"}
]
```

Save the example as `trace.json` and run `python -m rumbo steering --input trace.json`. The output reports one committed correction and one current verified receipt. Remove the last two events and the same correction remains committed, but there is no current work receipt. The command does not write to the project, enable any plugin behavior, or change existing Stop gates.
