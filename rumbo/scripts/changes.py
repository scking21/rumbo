"""Decisions that changed in the record between two prompts of a session, and not by that session.

Another session, the user's editor or a saved copy that was joined in can change the record while a session is open. The
agent there still works from what it read before. `show` keeps what the session last saw in its state directory and names
each change once. What the session changed itself stands in its transcript and is not repeated.
Imported by record.py, only for `show` with a session.
"""
import json
import os
import re

HEAD = ("rumbo: changed in the record since your last turn, and not in this conversation. Work from the new wording, and check what "
        "you already wrote against it:")
MAX_LINES = 5
MAX_READ = 24 * 1024 * 1024
FIELDS = ("status", "text", "quote", "due", "scope")
OBJECTIVE = "objective"


def state(record):
    """What a session sees of each decision, by id."""
    rows = {item["id"]: [item.get(field) or "" for field in FIELDS] for item in record.get("items") or []}
    return {"items": rows, OBJECTIVE: record["objective"]["text"]}


def _plain(text):
    """Text without the quoting that JSON, a shell and a script each add to it."""
    return re.sub(r"[\\\"'\s]+", " ", text).strip().lower()


def _work(path, start):
    """(everything this session's calls, results and user said since `start`, its commands on the record), as plain text."""
    said, commands = [], []
    with open(path, "rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        handle.seek(max(min(start, size), size - MAX_READ))
        for line in handle:
            if b'"assistant"' not in line and b'"user"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict) or entry.get("type") not in ("assistant", "user"):
                continue
            message = entry.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else [content]:
                text = block if isinstance(block, str) else json.dumps(block, ensure_ascii=False)
                said.append(_plain(text.replace("\\n", " ")))
                if isinstance(block, dict) and block.get("type") == "tool_use" and re.search(r"record\.(?:py|json)|hook\.py", text):
                    commands.append(text)
    return "\n".join(said), "\n".join(commands)


def _short(text, limit=160):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "\u2026"


def lines(before, now, transcript, start):
    """The changes from `before` to `now` that this session did not make, one line each."""
    old, new = before["items"], now["items"]
    changed = [key for key in dict.fromkeys(list(new) + list(old)) if old.get(key) != new.get(key)]
    goal = before.get(OBJECTIVE) != now[OBJECTIVE]
    if not changed and not goal:
        return []
    try:
        said, commands = _work(transcript, start)
    except (OSError, TypeError):
        said = commands = ""

    def named(key):
        return re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(key), commands)

    out = []
    if goal and _plain(now[OBJECTIVE]) not in said:
        out.append('Objective: now "%s" (was "%s")' % (_short(now[OBJECTIVE]), _short(before.get(OBJECTIVE) or "")))
    for key in changed:
        was, row = old.get(key), new.get(key)
        if row is None:
            if not named(key):
                out.append('%s was taken out (was [%s] "%s")' % (key, was[0], _short(was[1])))
            continue
        reworded = was is None or was[1:3] != row[1:3]
        if named(key) or (reworded and (_plain(row[1]) in said or _plain(row[2]) in said)):
            continue
        line = '%s %s [%s] "%s"' % (key, "is new:" if was is None else "is now", row[0], _short(row[1]))
        if row[3]:
            line += " (%s %s)" % ("until" if row[0] == "deferred" else "due", row[3])
        if was is not None:
            line += ' (was [%s]%s)' % (was[0], ' "%s"' % _short(was[1]) if was[1] != row[1] else "")
        out.append(line)
    if len(out) > MAX_LINES:
        out[MAX_LINES:] = ["%d more changed; read the record again" % (len(out) - MAX_LINES)]
    return [HEAD] + ["- " + line for line in out] if out else []


def size_of(path):
    try:
        return os.path.getsize(path)
    except (OSError, TypeError, ValueError):
        return 0
