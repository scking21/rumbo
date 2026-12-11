# Can a submit hook capture the source of an item?

**It can witness a particular submitted prompt. The ordinary Rumbo item still lacks a link to that prompt.** The sampled Claude UserPromptSubmit interface carries the prompt text, a session ID and an optional provider prompt ID. Using these fields, the prototype distinguished two identical “Saturday.” submissions without reading a transcript or retaining their text. When the prompt ID was absent it abstained. In two counterfactuals, the shipped plugin received the same two submissions with distinct prompt IDs. Changing which reply the later item was supposed to cite left every observed product output identical. [Registered protocol](https://github.com/scking21/rumbo/blob/e9e16aba78428e14a888ce443383c458f48341c6/experiments/intent-eight-hour/capture-prototype/PROTOCOL.md) · [Normal-entry evidence](evidence/baseline.json)

## What each source can establish

| Evidence the caller actually has | Prototype or shipped result |
| --- | --- |
| A trusted UserPromptSubmit delivery, including prompt ID | The prototype records a `hook-prompt` witness under the provided session and prompt IDs. Identical submissions with different IDs remain distinct. A retry with the same ID and content leaves state unchanged. Conflicting text at the same coordinate invalidates the witness. |
| A Stop callback, or a submit callback without a usable prompt ID | The prototype abstains from making a submit witness. A transcript path or the prompt currently being processed does not identify which earlier event supplied an item. |
| An explicitly supplied Anthropic SDK-format export **and a separately selected row UUID** | The prototype can observe that eligible ordinary user row under its session and return a `transcript-row` witness. This is additional caller-supplied evidence. The hook witness establishes no relationship to the row, even if the identifier strings coincide. The reader cannot attest how a caller chose the supplied UUID. |
| An existing record and its quote | The prototype reports the item as unbound, including for a unique quote. The real Codex local helper returned its stored wording. The real Claude Stop hook verified the presence of matching text somewhere in its supplied transcript. |
| A valid witness to one “Saturday.” and the stored quote | The prototype can display that the selected event carried the exact text. It leaves the item's source unbound. |
| A witness and a **separate trusted creation-time item binding** | The prototype compares complete source coordinates, including source kind and session. A valid twin receipt, a different session, or a different source kind produced a mismatch. This experiment supplied the expected binding as a separate input. The current plugin did not produce it. |

A negative control deliberately pointed **both** the external binding and the supplied receipt at the wrong twin. They matched and the item would have been attributed incorrectly if the external binding were trusted. All display results are labeled `source_evidence_only`. The prototype cannot turn a displayed quote into authorization, identify a human operator, or identify the proposal the user meant. [All 45 registered results](evidence/trials.json) · [Original fixtures and source-authority controls](../source-contract/README.md)

## What ran through the real plugin

Two synthetic Claude UserPromptSubmit calls each supplied “Saturday.” The snapshots contained two then four rows, so even the current row was present at each submit. Their optional hook IDs were deliberately distinct from the transcript UUIDs. The configured `show.sh` commands produced byte-identical summaries and left the same objective-only record. Neither call created a marker or a quote ledger. After the same preference item was written, the real Stop hook passed and wrote four fingerprints containing only the first session and date. The same words in a second session passed with an unchanged ledger.

The local Codex 0.3.18 ZIP was built from pinned Rumbo Git objects and used to initialize, check and open the same temporary record. The item lookup returned the stored preference and its quote. There were no numeric checks in the record. The [prior packaged-helper probe](../source-contract/evidence/entrypoints.json) exercised the rejected transcript argument. Both truth worlds produced the same digest for the entire observed result, `b1d01189d5a530d378c67e23cba60453685a9ad0929cb44fc42958a14de628c3`. The hypothetical source was physical line 2 in one world and line 4 in the other. This exercised the built package and configured hook commands on synthetic payloads in fresh temporary projects. No live provider session was used. [Baseline harness](baseline.py) · [Hook registration](https://github.com/scking21/rumbo/blob/38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a/rumbo/hooks/hooks.json#L3-L35) · [Codex wrapper](https://github.com/scking21/rumbo/blob/38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a/openai-plugin/rumbo/scripts/commitments.py#L10-L63)

The provider's hook schema documents the optional ID as a UUID for the prompt being processed and identifies its OpenTelemetry counterpart. The sampled transcript fixture exposes its independent row UUID field. The prototype uses the kind of ID each source actually supplied. The sampled Codex helper receives neither a submit event nor a transcript. Codex rollout exports have distinct formats, including one with physical row ordinals, as the preceding source-contract study documents. [Base hook fields](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/types.py#L347-L356) · [Submit fields](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/src/claude_agent_sdk/types.py#L424-L428) · [SDK fixture](https://github.com/anthropics/claude-agent-sdk-python/blob/c34ea6b06cd1bf820371297b8e82836fca0faa60/tests/test_sessions.py#L645-L671) · [Codex fixture](https://github.com/openai/codex/blob/6b36f44a934e7f73132781230186114521ddbb4a/codex-rs/app-server/tests/common/rollout.rs#L292-L321)

## What happens when the transcript changes

The supplied-row reader abstained on an unfinished last line, malformed JSON, a mismatch between two reads, a duplicated target UUID, loss of the requested row, or the wrong session. A complete or settled read allowed recovery in the two retry cases. Changes to unrelated rows and JSON spacing preserved a matching row. Rewriting the selected row's parent UUID while keeping its text invalidated the witness when the change was observed. Meta, queued, dialog, assistant and leading host-injected content all fell outside this ordinary-string contract. Both sampled Codex exports and the Rumbo Claude fixture without row IDs abstained. [Registered checks](design/tests.json) · [Observed cases](evidence/trials.json)

A separately labeled post-registration diagnostic exposed two limits of the snapshot check. A two-row file ending cleanly at a newline looked complete. Its selected row could be witnessed even though the complete fixture had five rows. The later selected UUID became observable only after the remaining rows arrived. After a previously witnessed row was removed, a new read abstained while the historical witness still verified the old text. Two identical reads establish agreement of the supplied bytes at those reads. They cannot prove full history, continued presence, or the absence of an intervening write. [Supplemental observations](evidence/limits.json)

## Portable implementation and replay

[The implementation](capture.py) uses only Python's standard library. A single-writer `WitnessJournal` takes a stable caller-owned key. It stores source kind, provider session and event identifiers, two domain-separated HMAC-SHA-256 values, and conflict state when needed. The text tag binds the entire exact submitted string. The envelope tag also binds the selected transcript row's fields. The serialized six-entry fixture journal contains no raw dialogue, transcript paths, neighbor text or complete hook payloads. A different key failed to verify the old entry. The replay key and all fixture content are public test data. Live delivery authentication, key custody, concurrent durable writes, record creation and host installation remain untested. [Saved synthetic journal](evidence/trials.json)

The library can be called inside a trusted callback with the provided hook object. The caller supplies the expected item source only if its own recorder has one.

```python
from capture import WitnessJournal

journal = WitnessJournal(local_key, saved_entries)
source = journal.observe_submit(hook_payload)
display = journal.inspect(recorded_quote, supplied=source)
# Without a separately bound source, display["binding"] is "unbound".
```

All 45 preregistered expectations matched on first execution and replay. Eleven cover submit handling, 17 cover supplied archives, 14 cover record binding and storage, and three cover the normal product paths. These cases deliberately include abstentions and one wrong external binding. Their count is a contract check on synthetic inputs. It does not measure production accuracy.

From this directory in a checkout containing the pinned Rumbo Git object and the preceding source-contract fixtures, run the following with Python 3.9 or newer and Git. The first command rebuilds the local ZIP in a temporary directory. Each script checks its output against the saved first result.

```sh
python3 -B baseline.py replay
python3 -B exercise.py replay
python3 -B limits.py replay
sha256sum --quiet -c SHA256SUMS
```
