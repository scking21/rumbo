# Can the existing record identify the source turn?

This capability study follows the context-window study. It concerns locating the captured user event when the same words occur twice. Recovering an antecedent or proving authorization is a different outcome.

## Registered before fixture execution

The Rumbo code pin is `38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a`. We expect the shipped Claude Stop path to check occurrence somewhere in accepted user text while discarding row identity. We expect the packaged Codex commitments helper to accept a supplied quote and lack a transcript input. An optional record ref is an authored string. Neither shipped path should resolve the intended occurrence from identical quotes and otherwise identical inputs. We will inspect source and execute normal entry points offline with temporary synthetic records to verify or correct those predictions.

We will compare four observed formats. The Rumbo Claude JSONL fixture has plain user rows without per-row IDs. The Anthropic Python Agent SDK CLI-compatible fixture has sessionId, uuid and parentUuid. OpenAI's minimal rollout fixture has session metadata and a model-input / plain user-event pair for the same input. Its paginated fixture adds ordinal to each physical row. Use just the plain user-event projection on this Codex bank to avoid double counting. Format sources are the pinned Rumbo tests, anthropics/claude-agent-sdk-python `c34ea6b06cd1bf820371297b8e82836fca0faa60` tests/test_sessions.py:645–671,753–783, and openai/codex `6b36f44a934e7f73132781230186114521ddbb4a` codex-rs/app-server/tests/common/rollout.rs:61–93,255–321 and codex-rs/rollout/src/tests.rs:490–524. These are published first-party fixtures. Samples and destructive transformations are constructed for this exercise. Only the supplied synthetic archive is in scope.

## Bank, actions and measurements

Use one common five-message sequence per format, with distinct subject-setting statements before two identical short replies, followed by one unique reply. The targets are both duplicate occurrences and that unique reply. External labels track source-event identity, including through physical reordering and rewrites. No label, subject or expected position enters a lookup. Log the returned physical row and its adjudicated status: correct association, wrong association, or abstention. If the target disappeared, returning a surviving different event is wrong. Also record how many targets remain available. Score each scenario separately and disclose repeated observations.

Freeze the following conditions before exercising the fixtures:

| Condition | Retrieval source |
| --- | --- |
| Original | Bytes and event identities as captured |
| Appended | New, unrelated user message after the final target |
| Rotated | Same bytes at a different, explicitly supplied path |
| Reformatted | Same JSON values, different serialized spacing on every row |
| First occurrence removed | Drop first subject and first reply, preserve any surviving native identifiers |
| Reordered | Exchange the two subject/reply groups and retain their native identifiers |
| Reissued identifiers | Exchange the groups and regenerate identifiers by position, including parent pointers and ordinal values where present |
| Missing archive | No bytes available to any arm |
| Missing pointer | Archive present but the record-to-source pointer is absent |
| Foreign archive | Same wording in an independently constructed different session, containing no original target |
| Substituted valid pointer | Replace each duplicate's pointer with the valid pointer to its twin; leave the unique one intact |

Treat removed/changed-order archives as constructed damage tests. File rotation presupposes a trusted caller supplies the relocated bytes. The recorder captures receipts for **all** submitted user events when emitted and binds one to each target. Both capture-time arms get extra information that the current record-to-source pipeline does not guarantee. Quote-only controls get a known, supplied archive with no pointer. Compare first, last and unique-only eligible matches. The native-pointer arm stores the captured source identity (session/thread namespace and per-row UUID or ordinal from a source format that supplies one), then requires exactly one identifier in its namespace and a matching quote on that eligible user row. The position arm stores the source namespace, physical row number and SHA-256 of the actual UTF-8 bytes through that physical row, including newlines. Match all parts and the eligible quote. With an absent archive or missing necessary pointer, abstain. Reusing an identifier for a different occurrence or giving the resolver a different valid pointer can defeat identity checks. Checksums attest to bytes and do not authenticate capture or semantic authority.

The independent normal-entry probe will exercise the Claude Stop hook using a throwaway project, compare indistinguishable duplicate cases and observe the ledger fields and missing-transcript behavior. It will exercise the packaged Codex local helper, including supported lookup and its handling of a transcript option, and check packaging boundaries. Separately inspect the Claude fixture rules for origin, meta rows, queued prompts and AskUserQuestion result authority. Do not infer all versions, installs, delegated identities or host behavior from these fixtures. Keep raw first observations, archive inputs, per-row outputs, counts, pinned source links, checksums and a deterministic Python standard-library offline replay. There are no product edits, personal transcripts or live plugin sessions.
