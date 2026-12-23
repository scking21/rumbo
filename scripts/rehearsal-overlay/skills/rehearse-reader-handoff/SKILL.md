---
name: rehearse-reader-handoff
description: Use when a new worker, restarted process or different environment is taking over unfinished work and the coordinator needs to check what the recipient actually recovered.
---

# Rehearse the receiver’s readback

Test whether the next worker is carrying the **same job**, not whether the sender's record looks complete.

1. The coordinator independently recovers the current accepted project, target, revision, exclusions, authorized location and assigned operator. For every open, blocked, unrun or verified outcome record its owner, next action (or closed disposition) and exact evidence references. Use non-secret references instead of recording credentials or private content. Scope changes require owner authority.
2. Give the worker the normal job handoff and ask for its own reconstructed packet **before revealing the coordinator's answer file**. Do not create both packets from one template, copy the answer into the readback, or use prior messages as instructions overriding current authority.
3. From this package, run `python3 scripts/rehearse.py handoff expected.json receiver.json`. The same file, symlink aliases and hard links are not two observations. The tool rejects them. Separately saved copies still do not establish independence; check the receiver’s provenance. Both files use the following shape (synthetic identifiers):

       {"project":"demo","revision":"r7","target":"candidate-A","location":"cloud","operator":"reader-2","excluded":["device"],"outcomes":[{"id":"qa","state":"blocked","owner":"reader-2","next":"wait-fixture","evidence":["receipt-1"]}]}

4. Exit 1 identifies disagreements by field/outcome without printing the expected or observed values. Recover the source of truth, correct the handoff and recheck. A worker switch is not implicit permission to transfer an active lease. Exit 2 means the packet is invalid. If an evidence list is absent or malformed, read its outcome ID, side and typed diagnostic. Other correctly declared rows may still be shown for triage when the project and target match. That is not acceptance, approval to start, or evidence that any row ran. An invalid packet never verifies a handoff.
5. Exit 0 means the two declared views match **at comparison time**. Verify the evidence references against their artifacts, the host/model against the actual worker, and the assigned operation against its authorization. The report always labels origin verification as not verified. Even an independently written correct answer and a repackaged copy can yield exactly the same comparison. Correlate the recipient’s original readback with the actual host-issued job and response before counting a handoff; a filename, packet field or claimed worker identity cannot authenticate it. Matching text does not establish authority, actual execution or completion. Use the normal Rumbo coordination and acceptance workflow for those checks. Continue independent authorized work while a disputed row is held.
