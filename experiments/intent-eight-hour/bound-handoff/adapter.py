"""Research single-writer item creation and optional source display."""

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile
from uuid import UUID

PREFIX = "rumbo-study/v1."


class InterruptedWrite(Exception):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def tag(key, domain, *parts):
    return hmac.new(key, canonical([domain, *parts]), hashlib.sha256).hexdigest()


def valid_id(value):
    if not isinstance(value, str) or len(value) != 36:
        return False
    try:
        return str(UUID(value)) == value.lower()
    except ValueError:
        return False


def coordinates(event):
    if not isinstance(event, dict) or event.get("hook_event_name") != "UserPromptSubmit":
        return None
    ids = [event.get("session_id"), event.get("prompt_id")]
    if not all(valid_id(i) for i in ids) or not isinstance(event.get("prompt"), str) or not event["prompt"].strip():
        return None
    return ids


def source_tag(key, project, coords, text):
    return tag(key, "hook-prompt", project, coords, text)


def item_tag(key, project, item, coords, text_tag):
    return tag(key, "item-creation", project, item, coords, text_tag)


def sign_current_item(key, project, item, current):
    ids = coordinates(current)
    if ids is None or not item["quote"] or item["quote"] not in current["prompt"]:
        return None
    content = source_tag(key, project, ids, current["prompt"])
    binding = item_tag(key, project, item, ids, content)
    return PREFIX + base64.urlsafe_b64encode(canonical([ids, content, binding])).decode("ascii")


def create(path, key, project, item, current=None, interrupt=None):
    """One cooperating writer owns this record. Bind only within this create operation."""
    if len(key) < 32 or not project or "ref" in item:
        raise ValueError("Expected project key, namespace and an unsigned item")
    path = Path(path)
    candidate = dict(item)
    receipt = sign_current_item(key, project, item, current)
    if receipt:
        candidate["ref"] = receipt
    record = json.loads(path.read_bytes())
    existing = next((r for r in record["items"] if r["id"] == item["id"]), None)
    if existing is not None:
        return "already_committed" if existing == candidate else "existing_item_preserved"
    record["items"].append(candidate)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as stream:
        temp = Path(stream.name)
        try:
            stream.write(json.dumps(record, indent=2) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        if interrupt == "before_replace":
            raise InterruptedWrite("before_replace")
        os.replace(temp, path)
        if interrupt == "after_replace":
            raise InterruptedWrite("after_replace")
    finally:
        temp.unlink(missing_ok=True)
    return "created_bound" if receipt else "created_unbound"


def open_source(key, project, row, receipt, supplied_events):
    """row is the current canonical item paired with the actually opened CLI result."""
    if not receipt or not isinstance(receipt, str) or not receipt.startswith(PREFIX):
        return "no_binding", None
    try:
        coords, content, binding = json.loads(base64.b64decode(receipt[len(PREFIX):], altchars=b"-_", validate=True))
        if not isinstance(coords, list) or len(coords) != 2 or not all(valid_id(x) for x in coords):
            return "invalid_binding", None
        if not all(isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)
                   for s in (content, binding)):
            return "invalid_binding", None
    except (ValueError, TypeError, UnicodeError):
        return "invalid_binding", None
    item = {k: v for k, v in row.items() if k != "ref"}
    if not hmac.compare_digest(binding, item_tag(key, project, item, coords, content)):
        return "item_mismatch", None
    matched = [e for e in supplied_events if coordinates(e) == coords]
    if len(matched) != 1:
        return "source_unavailable" if not matched else "ambiguous_source", None
    text = matched[0]["prompt"]
    if not hmac.compare_digest(content, source_tag(key, project, coords, text)):
        return "source_changed", None
    return "matched", text
