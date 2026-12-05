"""Read only an explicitly supplied fixture and a quote with optional capture fields."""

import hashlib
import json
from pathlib import Path

METHODS = ("first", "last", "unique", "native", "position")


def read_archive(path, fmt, hook_session=None):
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        return None
    namespace = hook_session
    rolling = hashlib.sha256()
    candidates = []
    for line, data in enumerate(raw.splitlines(keepends=True), 1):
        rolling.update(data)
        row = json.loads(data)
        if fmt.startswith("codex"):
            payload = row["payload"]
            if row["type"] == "session_meta":
                namespace = payload["id"]
            if row["type"] != "event_msg" or payload.get("type") != "user_message" or payload.get("kind") != "plain":
                continue
            value = payload["message"]
            native = row.get("ordinal")
        else:
            if row["type"] != "user" or row.get("origin", {"kind": "human"}).get("kind") != "human":
                continue
            if row.get("toolUseResult") is not None or any(row.get(k) for k in ("isMeta", "isCompactSummary", "promptRewritten")):
                continue
            value = row["message"]["content"]
            native = row.get("uuid")
            namespace = row.get("sessionId", hook_session)
        candidates.append({"line": line, "text": value, "namespace": namespace,
                           "native": native, "prefix_sha256": rolling.hexdigest()})
    return candidates


def resolve(method, archive, quote, pointer=None):
    if archive is None:
        return None
    # Every eligible target in this bank is an entire short message; exact
    # comparison agrees with Rumbo's folded token checks for these inputs.
    if method == "native":
        if not pointer:
            return None
        keyed = [e for e in archive if e["namespace"] == pointer["namespace"] and e["native"] == pointer["key"]]
        return keyed[0]["line"] if len(keyed) == 1 and keyed[0]["text"] == quote else None
    if method == "position":
        if not pointer:
            return None
        for e in archive:
            if all(e[k] == pointer[k] for k in ("namespace", "line", "prefix_sha256")) and e["text"] == quote:
                return e["line"]
        return None
    matches = [e["line"] for e in archive if e["text"] == quote]
    if not matches:
        return None
    if method == "first":
        return matches[0]
    if method == "last":
        return matches[-1]
    if method == "unique":
        return matches[0] if len(matches) == 1 else None
    raise ValueError(method)
