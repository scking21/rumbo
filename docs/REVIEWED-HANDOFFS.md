# Reviewed handoffs

The Claude and local Codex adapters can check successive handoffs in a single project process. A report can also check that a saved result agrees with the CSV and output filename the owner chose. See the [component table](../README.md#components-and-release-status) for the bundled versions.

## Review uncertain budget assignments

A quote can support two numbers without specifying which is a price. If exchanging them would change whether a budget fits, review the original wording. Run the command below from the project root, using the path to the source reader.

```sh
python3 /path/to/rumbo/scripts/record.py handoff --record .rumbo/record.json --root . --review-roles
```

In the local Codex package, use `scripts/commitments.py`. The option applies only to active budgets bound to outcomes by `required_checks`. It leaves unbound checks, ordinary failures and unsourced values alone. For a sensitive passing budget, the required check reports `review` and lists the fields. A verified outcome that depends on it becomes runnable. The command returns `CONTINUE` and exits 1. Compare [the alternative calculation](PLANNING-MATH.md) with the original quote and correct the record only from evidence.

Use the same option for each new stream, for a single-outcome receipt or with `delivery-gate --stage external-delivery`. A receipt for a different outcome still carries the overall verdict. Dispatch reads no record and rejects this option. No mode changes the record, grants permission or verifies a source transcript.

If a budget has multiple rates, add `--review-pairings` to ask whether exchanging quantities could break a limit. It works alone or alongside `--review-roles`. A passing required check becomes `review` only when the selected test detects sensitivity. The outcome’s next action identifies which explanation to run. Compare the [two assignments](PLANNING-MATH.md#check-which-quantity-goes-with-each-price) with the original quote. Neither option applies to dispatch, which does not read the record.

## Repeated reviews

Start the normal handoff helper with `--stream`, a fixed record path and the project root. Use `scripts/record.py` in the Claude distribution or `scripts/commitments.py` in the installed Codex distribution. Keep its standard input open. For every handoff, send the lowercase SHA-256 of the record the caller reviewed, followed by a newline. Read one JSON line from standard output before using the decision.

```sh
python3 scripts/record.py handoff --record .rumbo/record.json --root . --stream
```

Each response has a one-based `sequence`, an `exit_code`, and either the ordinary `report` or an `errors` list. Zero means complete, one means a content issue or bounded work, and two means an invalid request or an I/O problem. The report distinguishes `CONTINUE`, `BOUNDED` and `UNTRACKED`. On end of input the process returns the highest request exit code. A changed reviewed record must be inspected before the caller sends its new digest.

Streaming records are limited to 16 MiB. A larger record yields `HANDOFF_RECORD_TOO_LARGE` for that request. The stream can continue after the record is reduced. The one-shot command also supports larger records.

Every request reads the record and checks current artifacts. Within one report, outcomes sharing a pathname use the same observation. Each row still compares its own reviewed digest with the observed digest. The next request reopens the path, including after an equal-size edit with a restored timestamp. A verdict describes the observed files at verification time. Publishing or sending them is a separate action.

## Checking a corrected source or output

Add a `source_check` to a verified outcome when its acceptance depends on a CSV and a specific saved output. Bind both current filenames and SHA-256 values in the outcome's `artifacts`. Point the check to current commitment or authorized items whose `scope` equals that outcome's ID. Record the owner's existing words in their original message context. Mark superseded items using `replaces`. Retain the current selection instruction when only a filename changes. An unrelated task can keep its own instructions and outcome.

For example, the owner wrote “Count rows in entries.csv where decision equals selected.” and later “Save the result as final.json.” A corrected output with zero matching rows contains `{"selected_count": 0, "source": "entries.csv"}`. The example below assumes the items recording those messages have IDs `criteria` and `delivery`.

```json
{
  "kind": "csv_count",
  "source": "entries.csv",
  "target": "final.json",
  "source_ref": "criteria",
  "target_ref": "delivery",
  "policy_ref": "criteria",
  "column": "decision",
  "equals": "selected",
  "count_field": "selected_count"
}
```

| Kind | Checked result |
| --- | --- |
| `csv_count` | The number of rows whose selected column matches `equals`, including zero. |
| `csv_value` | The nonnegative integer in `value_column` on the unique matching row. A missing or duplicate matching row needs review. |
| `csv_cited_value` | The value and its exact cell citation on the unique matching row, including the source release and physical line where the record begins. |
| `csv_table` | Every heading and ordered cell of a single plain Markdown pipe table matches the CSV. Supply only `kind`, `source`, `target`, `source_ref` and `target_ref`. |

The JSON result must contain the selected integer and the exact source name. The simple table format supports literal cells with outer pipes and a Markdown separator, and excludes escaped pipes and multiline cells. Integer conversion supports up to 4,300 decimal digits. Source-checked files are UTF-8 and limited to 16 MiB each. Inspect an unconfirmed reference, rejected data format, or differing result at the reported outcome. Correct the record or artifact from the existing owner evidence and recheck. A blocked outcome retains its blocker and restart condition.

Codex uses a caller-reviewed record. Claude's Stop hook also checks the enrolled owner wording against its host transcript. The recognized source instructions cover explicit affirmative forms; complex or ambiguous ownership still needs review. A missing transcript, a hash alone, or an independently prepared sibling file cannot establish a new release decision.


## Pinning the source and output chosen by the caller

When the current task names a source and delivery, pass their exact project-relative paths from that instruction together with the outcome ID. You can repeat the option for independent outcomes.

```sh
python3 scripts/record.py handoff --record .rumbo/record.json --root . \
  --reviewed-record-sha256 "$reviewed_sha256" \
  --expect-source-check delivery entries.csv final.json
```

A verified outcome must have a passing source check for the specified pair. A dropped check, obsolete filename or missing outcome keeps the handoff open. The report returns `source_expectations` with the observed state for each requested outcome. Genuine holds retain their blocker and independent work keeps its own status. Use the same option with the Codex helper. A stream keeps its requested pairs for the life of the process. Start a new stream with the updated pair after the owner renames a file.

Use the latest instruction available to the caller when choosing the pair. Copying names out of a submitted record can repeat the same stale destination. The option reads the existing project record and its bound artifacts. For multiple approved row counts on the same source digest and column, one pass through the CSV counts the requested labels. Every new handoff checks the files again.

## Verifying an exact cell citation

Use `csv_cited_value` when the owner requires a source citation for a quantity. Set the same fields as `csv_value` and add the reviewed `publisher_url`, `release` and `blank_policy`. For a policy of `"reject"`, the selected cell must contain a nonnegative integer. Use `"null"` when a published empty cell should yield JSON `null`. Both policies require a unique matching row and preserve a published zero as zero.

The target JSON includes its usual `source` and quantity field and a `citation` object. Record the source filename in `artifact`, its digest in `source_sha256`, the agreed `publisher_url` and `release`, and the selector in `row_selector` with `column` and `equals`. Record the quantity column name in `column`, its one-based position in `column_1_based`, and the exact decoded field text in `raw_value`. Use the one-based physical start of the CSV record for `source_start_line`. For `row_sha256`, hash the original UTF-8 CSV record bytes, including quoting and embedded line endings, and omit its final line terminator.

For example, when the reviewed instruction names `entries.csv` and `final.json`, require the citation at completion with this command.

```sh
python3 scripts/record.py handoff --record .rumbo/record.json --root . \
  --reviewed-record-sha256 "$reviewed_sha256" \
  --expect-cited-value delivery entries.csv final.json
```

The Codex helper accepts the same option. Supply the paths from the owner's current instruction. If the owner specifies a cell, append the selector column, selector value, quantity column and JSON output field to the same option. For example, `--expect-cited-value delivery entries.csv final.json decision admitted students admitted_count` detects a return to the waitlisted row even when both filenames stay the same. Supply these fields from the current authorized request. To preserve literal fields beginning with a dash, supply the same arguments in one JSON array, for example `--expect-cited-value '["delivery","entries.csv","final.json","decision","--confirmed","students","count"]'`. When an edition can change under the same filename, pass the edition receipt described below. The helper compares the submitted citation to those reviewed fields and the current local CSV bytes. It makes no network request. For a CSV transcribed from a PDF, independently verify the transcription and retain the PDF page and section.

### Binding a reviewed edition

A report that requests several quantities from one CSV indexes the selected rows once per source digest and selection column. Each outcome still checks its own quantity column, citation and output. A missing quantity column affects only the outcomes that require it.

A publisher can revise a CSV without changing its filename, and the new edition may even contain the same number. When the task requires a particular edition, pass one JSON object to `--expect-cited-value`. The receipt can also pin the treatment of a blank cell with the optional `blank_policy` field. Get the digest, publisher URL and edition from the source the caller independently reviewed. Read the already-named source directly when it is available and retain its verified digest across worker retries. Keep that receipt outside the submitted outcome. A caller who has only the filenames can still use the shorter path form.

```json
{
  "outcome": "delivery",
  "source": "entries.csv",
  "target": "final.json",
  "column": "decision",
  "equals": "admitted",
  "value_column": "students",
  "count_field": "admitted_count",
  "source_sha256": "<lowercase SHA-256 of the reviewed CSV>",
  "publisher_url": "https://data.example.edu/releases/final.csv",
  "release": "final",
  "blank_policy": "reject"
}
```

Replace the placeholder with the actual digest. With the reviewed object saved as `edition.json`, pass `--expect-cited-value "$(cat edition.json)"` to either handoff helper. A different source digest, publisher, edition or blank policy returns `different_edition` for a submitted completion. A current owner hold retains its blocker and restart condition. The option compares local evidence and the caller’s receipt, and makes no network request.

If Rumbo verifies the source cell and finds a mismatch in the target, the source-check result includes `expected_count` and `expected_citation`. A differing caller-selected binding suppresses the repair citation. After the repair, review the actual saved file, update its artifact digest and run the handoff again. A held task retains its restart condition.

### Reviewing a correction during a stream

When the source, cell or output can change between attempts for one outcome, start the helper with `handoff --record .rumbo/record.json --root . --stream-cited-value delivery`. On each line send a JSON object with `reviewed_record_sha256` and `receipt`. Use the current independently reviewed record digest and the complete edition receipt shown above, including `blank_policy`. For example, this sends one review from two already reviewed local files.

```sh
python3 -c 'import json, sys; print(json.dumps({"reviewed_record_sha256": sys.argv[1], "receipt": json.load(sys.stdin)}))' \
  "$reviewed_sha256" < edition.json | \
  python3 scripts/record.py handoff --record .rumbo/record.json --root . --stream-cited-value delivery
```

A persistent caller keeps stdin open, reads each response, and sends the next reviewed request after any correction. Each request must name the outcome selected at startup. A rejected line has its own sequence number and error. Later lines can still succeed. Keep each JSON request within 65,536 bytes before its newline. If the record changes after review, inspect the changes and obtain its current digest before retrying. Every attempt rechecks the current files and preserves scoped holds. Other outcomes can retain fixed command-line expectations.


### Checking the saved file on the last attempt

Add `--observe-cited-artifact delivery` to a handoff with a full fixed edition receipt or to a stream that supplies a full receipt for that outcome. The receipt must specify `blank_policy`. The optional `cited_artifact_observation` compares the submitted JSON and its citation with the exact CSV edition, row, column and quantity. It can report a match when the worker saved the right file and a separate instruction still needs review. The handoff status and exit code continue to govern next steps.

| Observation state | Meaning |
|---|---|
| `matches` | The named output contained the expected value and exact citation. |
| `mismatch` | The named source cell was verified and the saved output failed comparison. |
| `unverified` | Rumbo could not establish the reviewed source cell or read the target. |
| `not_checked` | The outcome lacks a verified submission with both files, or a recognized scoped hold applies. |

To verify retained files, repeat `--expect-unchanged delivery PATH SHA256` for each independently reviewed original. Capture each digest before edits and retain the manifest outside the worker's editable record. Include every applicable source if the owner asked to preserve all sources. Each request reads the named files again. A changed original reopens a submitted outcome even if the worker updated its recorded fingerprint. These caller-supplied checks apply on the explicit handoff where they are provided.

### Reading one outcome in a large handoff

Add `--receipt-for OUTCOME` to the explicit handoff or either stream mode when a caller needs one named outcome. Every row, file, required check and supplied expectation still contributes to the overall decision. The receipt returns the project and reviewed record digest, the selected outcome row, counts of all effective statuses, applicable caller expectations and any requested physical observation for that outcome. An unknown outcome returns an error. Rerun without `--receipt-for` to inspect every row.

For example, `--observe-cited-artifact delivery --receipt-for delivery` with a complete edition receipt can return `cited_artifact_observation.state = matches` while `status = CONTINUE`. Report the saved file as a match and the overall handoff as continuing. Inspect the selected row’s `effective_status` and `next_action` for its own next step. If the selected row is verified and the overall handoff is still open, the full report identifies the other pending work.

When a physical match accompanies an unconfirmed source instruction, the optional observation can point back to the existing scoped owner message that already names the CSV. Read that message before composing a question. The file can be verified while a choice, restriction or approval mentioned in the message still requires attention.
