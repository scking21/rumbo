"""Decisions that changed in the record between two prompts of a session, and not by that session.

Another session, the user's editor or a saved copy that was joined in can change the record while a session is open. The
agent there still works from what it read before. `show` keeps hashes of what the session last saw in its state directory,
never the words, and names each change once. What the session changed itself stands in its transcript and is not repeated;
the wording from before is read there too.
Imported by record.py, only for `show` with a session.
"""
import hashlib
import json
import os
import re

HEAD = ("rumbo: changed in the record since your last turn, and not in this conversation. Work from the new wording, and check what "
        "you already wrote against it:")
MAX_LINES = 5
MAX_READ = 24 * 1024 * 1024
# A decision as `show` and `add` print it.
SHOWN = re.compile(r"^(?:\[(?P<status>\w+)\] (?P<id>\S+)|RECORDED (?P<added>\S+) \[(?P<as>\w+)\]) (?P<text>.+)$", re.M)

NOT_SHOWN = re.compile(r"^Not shown \(lookup --item ID\): (.+)$", re.M)


def digest(*values):
    return hashlib.sha256(json.dumps(values).encode("utf-8", "replace")).hexdigest()[:16]


def state(record):
    """What a session sees of the record, as hashes: each item's id with its wording and its standing."""
    rows = {digest(item["id"]): [digest(item["text"], item["quote"]),
                                 digest(item["status"], item.get("due") or "", item.get("scope") or "")]
            for item in record.get("items") or []}
    return {"items": rows, "objective": digest(record["objective"]["text"])}


def _plain(text):
    """Text without the quoting that JSON, a shell and a script each add to it."""
    return re.sub(r"[\\\"'\s]+", " ", text).strip().lower()


def _work(path, start):
    """From a transcript: (what this session's calls, results and user said since `start`, as plain text; its commands on
    the record since then; each decision as the hooks and `add` last printed it: {id: (status, text)})."""
    said, commands, shown = [], [], {}
    with open(path, "rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, size - MAX_READ))
        while True:
            at, line = handle.tell(), handle.readline()
            if not line:
                break
            printed = b"[" in line and (b"rumbo record" in line or b"RECORDED " in line)
            if not printed and (at < start or b'"assistant"' not in line and b'"user"' not in line):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict):
                continue
            hook = entry.get("attachment")
            if entry.get("type") == "attachment" and isinstance(hook, dict) and isinstance(hook.get("content"), str):
                _read_shown(hook["content"], shown)
            if entry.get("type") not in ("assistant", "user"):
                continue
            message = entry.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else [content]:
                if isinstance(block, dict) and block.get("type") == "tool_result" and isinstance(block.get("content"), str):
                    _read_shown(block["content"], shown)
                if at < start:
                    continue
                text = block if isinstance(block, str) else json.dumps(block, ensure_ascii=False)
                said.append(_plain(text.replace("\\n", " ")))
                if isinstance(block, dict) and block.get("type") == "tool_use" and re.search(r"record\.(?:py|json)|hook\.py", text):
                    commands.append(text)
    return "\n".join(said), "\n".join(commands), shown


def _read_shown(text, shown):
    for match in NOT_SHOWN.finditer(text):
        for key in re.split(r",\s*", match[1]):
            shown.setdefault(key.rstrip("."), None)
    for match in SHOWN.finditer(text):
        shown[match["id"] or match["added"]] = (match["status"] or match["as"], match["text"])


def _short(text, limit=160):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "\u2026"


def lines(before, record, transcript, start):
    """What changed from the state `before` to this record without this session's doing, one line each."""
    old, now = before["items"], state(record)
    new, items = now["items"], {digest(item["id"]): item for item in record.get("items") or []}
    changed = [key for key in dict.fromkeys(list(new) + list(old)) if old.get(key) != new.get(key)]
    goal = before["objective"] != now["objective"]
    if not changed and not goal:
        return []
    try:
        said, commands, shown = _work(transcript, start)
    except (OSError, TypeError):
        said, commands, shown = "", "", {}
    known = {digest(key): (key,) + (row or ("", "")) for key, row in shown.items()}

    def named(key):
        return re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(key), commands)

    out, unknown = [], 0
    if goal and _plain(record["objective"]["text"]) not in said:
        out.append('Objective: now "%s"' % _short(record["objective"]["text"]))
    for key in changed:
        was, item, seen = old.get(key), items.get(key), known.get(key)
        if item is None:
            if seen is None:
                unknown += 1
            elif not named(seen[0]):
                out.append("%s was taken out" % seen[0] + (' (was [%s] "%s")' % (seen[1], _short(seen[2])) if seen[1] else ""))
            continue
        reworded = was is None or was[0] != new[key][0]
        if named(item["id"]) or (reworded and (_plain(item["text"]) in said or _plain(item["quote"]) in said)):
            continue
        line = '%s %s [%s] "%s"' % (item["id"], "is new:" if was is None else "is now", item["status"], _short(item["text"]))
        if item.get("due"):
            line += " (%s %s)" % ("until" if item["status"] == "deferred" else "due", item["due"])
        if was is not None and seen and seen[1]:
            line += " (was [%s]%s)" % (seen[1], ' "%s"' % _short(seen[2]) if reworded else "")
        out.append(line)
    if unknown:
        out.append("%d that this conversation was not shown %s taken out" % (unknown, "was" if unknown == 1 else "were"))
    if len(out) > MAX_LINES:
        out[MAX_LINES:] = ["%d more changed; read the record again" % (len(out) - MAX_LINES)]
    return [HEAD] + ["- " + line for line in out] if out else []


def size_of(path):
    try:
        return os.path.getsize(path)
    except (OSError, TypeError, ValueError):
        return 0
