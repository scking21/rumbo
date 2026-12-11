"""Offline source-witness prototype. Pass trusted hook events or an explicit snapshot reader."""

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Source:
    kind: str
    session: str
    event: str

    def coordinates(self):
        return [self.kind, self.session, self.event]


def packed(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def valid_uuid(value):
    if not isinstance(value, str) or len(value) != 36:
        return False
    try:
        return str(UUID(value)) == value.lower()
    except ValueError:
        return False


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def single_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


INJECTED_PREFIX = re.compile(r"\s*<(system-reminder|ci-monitor-event|create-pr-command|local-command-stdout)(?=[\s>])")


def reject_non_json_number(value):
    raise ValueError("non-JSON number: " + value)


def ordinary_text(row):
    message = row.get("message")
    if row.get("type") != "user" or not isinstance(message, dict) or message.get("role") != "user":
        return None
    origin = row.get("origin", {"kind": "human"})
    if not isinstance(origin, dict) or origin.get("kind") != "human" or "toolUseResult" in row:
        return None
    if any(row.get(flag) for flag in ("isMeta", "isCompactSummary", "promptRewritten", "isSidechain")):
        return None
    text = message.get("content")
    return text if is_text(text) and not INJECTED_PREFIX.match(text) else None


class WitnessJournal:
    """A single writer owns this dictionary and a separate persistent random key."""

    def __init__(self, key, entries=None):
        if not isinstance(key, bytes) or len(key) < 32:
            raise ValueError("Supply a local key of at least 32 bytes")
        self.key = key
        self.entries = {} if entries is None else entries

    def tag(self, purpose, source, payload):
        material = packed(["source-witness-v1", purpose, source.coordinates(), payload])
        return hmac.new(self.key, material, hashlib.sha256).hexdigest()

    def store(self, source, text, envelope):
        slot = packed(source.coordinates()).decode()
        entry = {"text_tag": self.tag("text", source, text), "envelope_tag": self.tag("envelope", source, envelope)}
        previous = self.entries.get(slot)
        if previous is not None and previous != entry:
            self.entries[slot] = {"conflict": True}
            return None
        self.entries[slot] = entry
        return source

    def observe_submit(self, event):
        """No archive access, raw prompt or path in persistent state."""
        if not isinstance(event, dict) or event.get("hook_event_name") != "UserPromptSubmit":
            return None
        session, event_id, prompt = event.get("session_id"), event.get("prompt_id"), event.get("prompt")
        if not valid_uuid(session) or not valid_uuid(event_id) or not is_text(prompt):
            return None
        return self.store(Source("hook-prompt", session, event_id), prompt, prompt)

    def observe_row(self, session, row_uuid, read_snapshot):
        """Caller selects an export and the native row ID; never derive either from a quote."""
        if not valid_uuid(session) or not valid_uuid(row_uuid):
            return None
        try:
            raw = read_snapshot()
            if not isinstance(raw, bytes) or not raw.endswith(b"\n") or raw != read_snapshot():
                return None
            rows = [json.loads(line.decode("utf-8"), object_pairs_hook=single_keys, parse_constant=reject_non_json_number)
                    for line in raw.splitlines()]
        except (OSError, ValueError, RecursionError):
            return None
        if any(not isinstance(row, dict) or row.get("sessionId") != session or not valid_uuid(row.get("uuid"))
               for row in rows):
            return None
        source = Source("transcript-row", session, row_uuid)
        matches = [row for row in rows if row["uuid"] == row_uuid]
        if len(matches) != 1:
            if len(matches) > 1 and any(row != matches[0] for row in matches[1:]):
                self.entries[packed(source.coordinates()).decode()] = {"conflict": True}
            return None
        row = matches[0]
        text = ordinary_text(row)
        if text is None:
            slot = packed(source.coordinates()).decode()
            if slot in self.entries:
                self.entries[slot] = {"conflict": True}
            return None
        return self.store(source, text, row)

    def inspect(self, quote, supplied=None, bound_source=None):
        """bound_source is an independent, caller-owned creation binding, never a record's authored ref."""
        result = {"display": "no_verified_text", "binding": "unbound", "authority": "source_evidence_only"}
        if not isinstance(supplied, Source) or not is_text(quote):
            return result
        saved = self.entries.get(packed(supplied.coordinates()).decode(), {})
        tag = saved.get("text_tag")
        if not isinstance(tag, str) or not hmac.compare_digest(tag, self.tag("text", supplied, quote)):
            return result
        result["display"] = "witnessed_exact_text"
        if bound_source is not None:
            result["binding"] = "matches_separately_bound_source" if supplied == bound_source else "binding_mismatch"
        return result
