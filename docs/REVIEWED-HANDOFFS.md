# Reviewed handoffs

Claude adapter 0.3.35 and Codex adapter 0.3.10 can check successive handoffs in a single project process. A report can also check that a saved result agrees with the CSV and output filename the owner chose. The bundled MCP engine is 0.3.6.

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
