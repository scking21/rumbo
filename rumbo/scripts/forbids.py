"""Exact text the user ruled out, held before it is written to a file or run in a command.

An item of the record may list strings in "never". While the item is in force, the PreToolUse hooks hold a file
write or a Bash command that would add one of them, once: the reason names the text and the user's words, and the
same thing sent again passes, since the agent may know that the rule does not cover this use.
"""
import hashlib
import os
import re

MAX_HOLDS = 20       # per session, so a rule that fits badly cannot stand in the way for long
MAX_READ = 4 * 1024 * 1024
NOT_IN_FORCE = ("done", "exploring", "uncertain", "deferred", "draft")
# Programs that look for text or show it; the text in their arguments goes nowhere.
READS = re.compile(r"^(?:\w+=\S*\s+)*(?:sudo\s+)?(?:(?:e|f|z)?grep|rg|ag|ack|git\s+(?:-C\s+\S+\s+)?(?:grep|log|show|diff|blame)"
                   r"|gh\s+search|(?:\S*python[\d.]*\s+(?:-\w\s+)*)?[\"']?\S*record\.py)(?=\s|[\"']|$)")
DASH = "\u2014"
WORDS_FOR = ((re.compile(r"\bem[- ]?dash(?:es)?\b", re.I), DASH), (re.compile(r"\ben[- ]?dash(?:es)?\b", re.I), "\u2013"),
             (re.compile(r"\bforce[- ]push(?:es|ed|ing)?\b", re.I), "--force"))
RULES_OUT = re.compile(r"\b(?:never|no|not|don'?t|do not|without|avoid|stop|forbidden|banned)\b", re.I)
QUOTED = re.compile(r"\"([^\"\n]{4,60})\"|`([^`\n]{4,60})`|\u201c([^\u201d\n]{4,60})\u201d|(?<!\w)'([^'\n]{4,60})'(?!\w)"
                    r"|\b([A-Z]\w+(?:-[A-Z]\w+)+)\b")


def rules(record):
    """(item, text) for each string an item in force rules out."""
    items = record.get("items") or []
    replaced = {ref for item in items for ref in item.get("replaces") or []}
    return [(item, text) for item in items for text in item.get("never") or []
            if item.get("status") not in NOT_IN_FORCE and item.get("id") not in replaced]


def pattern(text):
    """The text in any letter case and spacing; as a whole word where it begins or ends with one."""
    body = r"\s+".join(re.escape(part) for part in text.split())
    return re.compile((r"(?<![\w-])" if re.match(r"[\w-]", text.strip()) else "") + body +
                      (r"(?![\w-])" if re.search(r"\w$", text.strip()) else ""), re.I)


def commands(text):
    """The simple commands of a shell line: split at ; & | and new lines outside quotes. A here-document's lines
    stay with the command that reads it."""
    parts, start, quote, index, ends = [], 0, None, 0, None
    while index < len(text):
        char = text[index]
        if ends:
            stop = text.find("\n", index)
            stop = len(text) if stop < 0 else stop
            line, index = text[index:stop], stop + 1
            if line.strip() == ends:
                parts.append(text[start:index])
                start, ends = index, None
            continue
        if char == "\\" and quote != "'":
            index += 2
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in "\"'":
            quote = char
        elif char in ";&|\n":
            here = re.search(r"<<-?\s*[\"']?(\w+)[\"']?[^\n]*$", text[start:index]) if char == "\n" else None
            if here:
                ends = here.group(1)
            else:
                parts.append(text[start:index])
                start = index + 1
        index += 1
    return parts + [text[start:]]


def _before(tool_input, target):
    """What the write replaces, so text that was there already is not held against it."""
    if isinstance(tool_input.get("content"), str):
        try:
            with open(target, encoding="utf-8", errors="replace") as handle:
                return handle.read(MAX_READ)
        except (OSError, TypeError, ValueError):
            return ""
    edits = tool_input.get("edits") if isinstance(tool_input.get("edits"), list) else []
    return "\n".join(text for text in [tool_input.get("old_string")] +
                     [edit.get("old_string") for edit in edits if isinstance(edit, dict)] if isinstance(text, str))


def found(record, payload, R):
    """(key, item, text, is a command) for each ruled out text that this write or command would add."""
    ruled, tool_input = rules(record), payload.get("tool_input")
    if not ruled or not isinstance(tool_input, dict):
        return []
    command = tool_input.get("command")
    if isinstance(command, str):
        added = "\n".join(part for part in commands(command) if not READS.match(part.strip()))
        before, place = "", command
    else:
        added = R._written_text(tool_input)
        if added is None:
            return []
        base = payload.get("cwd") if isinstance(payload.get("cwd"), str) else os.getcwd()
        place = os.path.join(base, str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""))
        before = None
    out = []
    for item, text in ruled:
        hits = len(pattern(text).findall(added))
        if not hits:
            continue
        if before is None:
            before = _before(tool_input, place)
        if hits > len(pattern(text).findall(before)):
            key = hashlib.sha256("\n".join((item["id"], text, place)).encode("utf-8", "replace")).hexdigest()[:16]
            out.append((key, item, text, isinstance(command, str)))
    return out


def reason(hits):
    lines = ["rumbo: this %s was held before it %s, because it has text the user ruled out:" % (
        ("command", "ran") if hits[0][3] else ("write", "was made"))]
    lines += ['- "%s", by %s: "%s"' % (text, item["id"], item["quote"][:300]) for _key, item, text, _is in hits]
    lines.append("Take it out and send it again. If the user's rule does not cover this use, send the same again: "
                 "it will not be held twice.")
    return "\n".join(lines)


def suggestions(quote):
    """Exact text that a rule of the user's rules out, for the agent to confirm: what it quotes after its "never",
    a hyphenated name such as Co-Authored-By, an em dash, --force for a force push."""
    start = RULES_OUT.search(quote)
    if not start:
        return []
    rest = quote[start.end():]
    # `never push to "main"` names a place, not text.
    texts = [next(group for group in match.groups() if group) for match in QUOTED.finditer(rest)
             if not re.search(r"\b(?:to|on|onto|from|in|into|at|of|branch|file|folder)\s*$", rest[:match.start()], re.I)]
    return list(dict.fromkeys(texts + [text for words, text in WORDS_FOR if words.search(rest)]))[:5]


def cmd_never(args, R):
    """never ID [TEXT ...] [--clear]: set the exact text that an item rules out."""
    texts = [text for text in args.texts if text.strip()]
    if bool(texts) == args.clear:
        print("NEVER_USAGE: give the exact text the item rules out, or --clear")
        return 2

    def build(record):
        item = next((item for item in record.get("items") or [] if item.get("id") == args.id), None)
        if item is None:
            return 1, "ITEM_NOT_FOUND: %s" % args.id
        if args.clear:
            item.pop("never", None)
        else:
            item["never"] = list(dict.fromkeys((item.get("never") or []) + texts))
        done.append(item)
        return []

    done = []
    _none, problem = R._capture().append_item(args.record, build, R)
    if problem:
        code, message = problem
        print(message)
        return code
    item = done[0]
    if args.clear:
        print("CLEARED %s: nothing is held for it" % item["id"])
        return 0
    print("HOLDS %s: a write or command that adds %s is held once before it goes through" % (
        item["id"], " or ".join(map(R._display_json, item["never"]))))
    if item.get("status") in NOT_IN_FORCE:
        print("It holds nothing while its status is %s." % item["status"])
    return 0
