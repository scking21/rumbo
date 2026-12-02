"""Synthetic source producer. Labels stay in the scorer's sidecar."""

import hashlib
import json
import uuid

FORMATS = ("rumbo-claude", "anthropic-uuid", "codex-plain", "codex-ordinal")
SCENARIOS = (
    "original", "appended", "rotated", "reformatted", "first-removed", "reordered",
    "reissued-identifiers", "missing-archive", "missing-pointer", "foreign-archive",
    "substituted-pointer",
)
TEXT = {
    "garden": "I will give you the day for the garden cart.",
    "first": "Saturday.",
    "library": "I will give you the day for the library return.",
    "second": "Saturday.",
    "unique": "Bring the red folder.",
    "extra": "The map is upstairs.",
}
TARGETS = ("first", "second", "unique")
BASE = ("garden", "first", "library", "second", "unique")
STAMP = "2025-01-03T12:00:00.000Z"


def identifier(seed):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "https://example.invalid/receipt-study/" + seed))


def group(fmt, namespace, message, serial):
    text = TEXT[message]
    if fmt == "rumbo-claude":
        return [{"type": "user", "origin": {"kind": "human"},
                 "message": {"role": "user", "content": text}}]
    if fmt == "anthropic-uuid":
        return [{"type": "user", "uuid": identifier(f"{namespace}/{serial}"),
                 "parentUuid": identifier(f"{namespace}/{serial - 1}") if serial else None,
                 "sessionId": namespace, "message": {"role": "user", "content": text}}]
    model_input = {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}
    user_event = {"type": "user_message", "message": text, "kind": "plain"}
    rows = [{"timestamp": STAMP, "type": "response_item", "payload": model_input},
            {"timestamp": STAMP, "type": "event_msg", "payload": user_event}]
    if fmt == "codex-ordinal":
        for j, row in enumerate(rows):
            row["ordinal"] = 1 + serial * 2 + j
    return rows


def header(fmt, namespace):
    if not fmt.startswith("codex"):
        return []
    payload = {"session_id": namespace, "id": namespace, "timestamp": STAMP, "cwd": ".",
               "originator": "test_originator", "cli_version": "test_version", "base_instructions": None}
    row = {"timestamp": STAMP, "type": "session_meta", "payload": payload}
    if fmt == "codex-ordinal":
        payload["history_mode"] = "paginated"
        row["ordinal"] = 0
    return [row]


def make_source(fmt, scenario):
    foreign = scenario == "foreign-archive"
    namespace = identifier(fmt + ("/foreign" if foreign else "/capture"))
    hook_session = namespace if fmt == "rumbo-claude" else None
    path = f"{fmt}/" + ("rotated/new.jsonl" if scenario == "rotated" else "source.jsonl")
    if scenario == "missing-archive":
        return path, None, hook_session, {}, {}

    order = list(BASE)
    if scenario == "appended":
        order.append("extra")
    if scenario == "first-removed":
        order = order[2:]
    if scenario in {"reordered", "reissued-identifiers"}:
        order = order[2:4] + order[:2] + order[4:]
    upstream_index = {label: i for i, label in enumerate(BASE + ("extra",))}
    parts = []
    rolling = hashlib.sha256()
    sidecar = {}
    captures = {}

    def emit(row):
        separators = (", ", ": ") if scenario == "reformatted" else (",", ":")
        raw = (json.dumps(row, separators=separators) + "\n").encode("utf-8")
        rolling.update(raw)
        parts.append(raw)

    for row in header(fmt, namespace):
        emit(row)
    for index, label in enumerate(order):
        serial = index if scenario == "reissued-identifiers" else upstream_index[label]
        rows = group(fmt, namespace, label, serial)
        for row in rows:
            emit(row)
        # The last physical row of a Codex fixture pair represents the submitted
        # user event. In the Claude templates the group is a single user row.
        sidecar[len(parts)] = ("foreign-" if foreign else "") + label
        native = row.get("uuid", row.get("ordinal"))
        # Capture every event on submission, including non-targets; the returned
        # registry models the capture integration absent from ordinary records.
        captures[label] = {
            "quote": TEXT[label],
            "native": {"namespace": namespace, "key": native} if native is not None else None,
            "position": {"namespace": namespace, "line": len(parts), "prefix_sha256": rolling.hexdigest()},
        }
    return path, b"".join(parts), hook_session, sidecar, captures
