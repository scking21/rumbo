# Pin the approved delivery surface

Use this when an owner asks for a deliverable on a specific surface and wants to prevent a successful proxy test from displacing it. An internal experiment can remain useful. Keep it out of the proposed deliverables and label any observation from it `internal`.

## Set up an independent owner pin

A trusted host first consults the owner's current approval outside the worker's record. Capture the owner-approved scope as JSON in the authorized project `.rumbo/delivery-scope.json`:

```json
{"version":1,"approval_id":"owner-request-2","required":{"PRIMARY":"installed-client"},"forbidden":["downloadable-web-preview"]}
```

Record the exact byte SHA-256 and approved approval ID in `.rumbo/delivery-scope-pin.json`:

```json
{"approval_id":"owner-request-2","sha256":"<scope-file SHA-256>"}
```

**Keep the authoritative digest and current approval in trusted host storage outside the worker-writable project.** The host supplies that exact digest via `--approved-scope-sha256` to every guarded command. Do not fill the flag using an untrusted digest, project file, worker receipt or a hash calculated from then-current worker-controlled scope bytes. Pin both decision files in the authorized project, never copy them from a worker's ledger. If the owner explicitly changes the agreement, create a new approval ID and update the host's digest and both files. In-flight commands seeing mismatched inputs hold; re-read the latest owner approval. An old result cannot upgrade itself to that revision.

An opted-in project with either decision file present never treats a no-flag handoff as a legacy success. If *both* are removed, the host's pinned invocation still holds; if both are replaced the external expected digest holds the replacement. A legacy handoff with a relocated (symlinked) record directory is unchanged if it has neither delivery control entry nor any explicit guard options. Otherwise a symlinked directory holds and is never accepted as an approval source. The local CLI cannot tell a genuinely unscoped project from one where both files and the host-supplied anchor were omitted. A worker who can invoke a different command therefore receives no delivery authority from a successful generic handoff. The trusted dispatcher or delivery coordinator, not the worker, has to run the guarded command in the correct project and act on its result. This is not tool interception, an OS sandbox, authentication of human approval, proof of the observer's identity or semantic review.

## Check dispatch, then check actual delivery

A proposed plan binds to the current approval ID and digest. For **dispatch** its `deliverables` rows must give `outcome` and `surface`; the exact published artifact does not need to exist yet. For **handoff/external-delivery** the same rows additionally include `path` (normalized project-relative artifact path) and lowercase `sha256`. Set `version: 1`, `approval_id`, `approval_sha256`, and `deliverables` at top level. Each required outcome is named once. Dispatch does not read the worker record and rejects `--reviewed-record-sha256`; that option is only for handoff or external delivery. Use the agreed machine-readable surface identifiers; the helper does not guess aliases or infer a surface from a filename or web URL.

```sh
python3 record.py delivery-gate --stage dispatch --root PROJECT --record PROJECT/.rumbo/record.json \
  --approved-scope-sha256 OWNER_APPROVED_DIGEST --delivery-plan PLAN.json
```

The trusted caller captures and independently reviews actual surface observations in another JSON file (outside the worker's authority) and retains its digest. The top level is `version: 1`, `approval_id`, `approval_sha256`, and `observations`. Each observation includes the plan's exact `outcome`, `surface`, `path`, `sha256`, plus `purpose` (`internal` or `delivery`), and booleans `observed` and `passed`. Never invent proof or count a proxy. Bind delivery proof to one specific observation of the required surface and actual artifact.

```sh
python3 record.py delivery-gate --stage external-delivery --root PROJECT --record PROJECT/.rumbo/record.json \
  --approved-scope-sha256 OWNER_APPROVED_DIGEST --delivery-plan PLAN.json \
  --delivery-proof OBSERVATIONS.json --delivery-proof-sha256 HOST_OBSERVATION_DIGEST
```

The bundled Codex `scripts/commitments.py` takes the same explicit flags. Add the same four guard options to normal `handoff` (including streaming or compact receipt runs) to apply the same checks without an external action. Unconfigured legacy handoffs retain their behavior. A stage can hold while independent work proceeds. Dispatch `PASS` says the plan matches scope, not that the artifact exists. At delivery the exact observed passing receipt, current owner approval and freshly read verified artifact must agree, and the overall handoff must be complete. In compact output an outcome may still say it verified saved bytes even while `delivery_gate.status: HOLD` and the whole report is non-complete. Use the overall result, not one green row. No command dispatches work, transmits a file, authorizes publication, or guarantees bytes don't change after verification. Bind any external send to the separately authorized exact artifact at the point of action.
