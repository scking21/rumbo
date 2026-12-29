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
RULES_OUT = re.compile(r"\b(?:never|no|not|don'?t|won'?t|do not|without|avoid|stop|forbidden|banned)\b", re.I)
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


HERE = re.compile(r"<<-?[^\S\n]*(?:\"([^\"\n]+)\"|'([^'\n]+)'|\\?([\w.-]+))")
SHELL_WRITE = re.compile(r"^(?:\w+=\S*\s+)*(?:sudo\s+)?(cat|tee)\b")
TARGET = re.compile(r"(?<![\d&>])>>?[^\S\n]*(?:\"([^\"\n]+)\"|'([^'\n]+)'|([^\s;&|<>()]+))")
TEE_TARGET = re.compile(r"\btee(?:[^\S\n]+-\S+)*[^\S\n]+(?:\"([^\"\n]+)\"|'([^'\n]+)'|([^\s;&|<>()]+))")


def commands(text):
    """The simple commands of a shell text: split at ; & | and new lines outside quotes. A here-document's lines
    go to the command that reads it, or to the one it is piped into."""
    return [head + "".join(body) for head, body in _split(text)]


def _split(text):
    """[[command, [its here-documents' lines, joined, ...]]]."""
    parts, start, quote, index, waiting = [["", []]], 0, None, 0, []
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in "\"'":
            quote = char
        elif char == "<":
            here = HERE.match(text, index)
            if here and text[index:index + 3] != "<<<":
                waiting.append([len(parts) - 1, next(filter(None, here.groups()))])
                index = here.end()
                continue
            if text.startswith("<<<", index):
                index += 3
                continue
        elif char in ";&|\n" and not (char == "&" and text[index - 1:index] in (">", "<")):
            parts[-1][0] = text[start:index]
            start = index + 1
            if char == "|" and text[index + 1:index + 2] != "|" and text[index - 1:index] != "|":
                for here in waiting:
                    if here[0] == len(parts) - 1:
                        here[0] += 1
            parts.append(["", []])
            if char == "\n" and waiting:
                for owner, ends in waiting:
                    body = start
                    while True:
                        stop = text.find("\n", start)
                        stop = len(text) if stop < 0 else stop
                        line, start = text[start:stop], stop + 1
                        if line.strip() == ends or stop == len(text):
                            break
                    done = start - len(line) - 1 if line.strip() == ends else len(text)
                    parts[owner][1].append("\n" + text[body:done])
                waiting, index = [], start
                continue
        index += 1
    parts[-1][0] = text[start:]
    return parts


def shell_writes(command):
    """[(target, text)] for each file a command fills from a here-document with cat or tee, the way an agent
    writes a file without a write tool. A target the shell still has to expand is given as written."""
    out = []
    for head, bodies in _split(command) if "<<" in command else ():
        program = SHELL_WRITE.match(head.strip())
        if program and bodies:
            target = (TEE_TARGET if program.group(1) == "tee" else TARGET).search(head)
            if target:
                out.append((next(filter(None, target.groups())), "".join(bodies)[1:]))
    return out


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


# A tool or product ruled out by name: "Never use Redis for the queue", "No GraphQL", "Mapbox is out". Not a name that
# only describes another word ("No Windows build"), nor a day, a month or a language.
_NAME = (r"(?P<name>(?!(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day|(?:January|February|March|April|May|June|July|August|September|October|"
         r"November|December|English|British|American|German|French|Spanish|Latin|Roman|I|OK|No|Never|Please|CAPITALS|CAPS)\b)"
         r"(?:[A-Z][\w+#-]*[\w+#]|[a-z]+[A-Z]\w*)(?:\.[a-z]{2,3}\b)?)")
_ENDS = r"(?=\s*(?:[.,;:!)]|$)|\s+(?:for|in|on|at|and|or|here|anymore|any more|again|because|since|until|instead|either|anywhere|ever)\b)"
NAMED = (re.compile(r"\b(?i:use|using|add|adding|install|import|include|bring in|switch to|move to|go with|no|without|avoid|skip|drop|ditch|and|or)\s+" + _NAME + _ENDS),
         re.compile(r"^" + _NAME + r"\s+(?:is|are) (?:out|off the table|forbidden|banned|not allowed)\b"))


def names(quote):
    """The tools and products that the user's sentence rules out by name."""
    if NAMED[1].search(quote):
        return [NAMED[1].search(quote).group("name")]
    start = RULES_OUT.search(quote) or re.match(r"(?:skip|drop|ditch)\b", quote, re.I)
    if not start or re.match(r"no\s*,", quote, re.I) or re.search(r"\b(?:instead of|rather than|unless|except|without)\b", quote[start.end():], re.I):
        return []
    return list(dict.fromkeys(match.group("name") for match in NAMED[0].finditer(quote[start.start():])))


def suggestions(quote):
    """Exact text that a rule of the user's rules out, for the agent to confirm: what it quotes after its "never",
    a hyphenated name such as Co-Authored-By, an em dash, --force for a force push."""
    start = RULES_OUT.search(quote)
    if not start:
        return names(quote)[:5]
    rest = quote[start.end():]
    # `never push to "main"` names a place, not text.
    texts = [next(group for group in match.groups() if group) for match in QUOTED.finditer(rest)
             if not re.search(r"\b(?:to|on|onto|from|in|into|at|of|branch|file|folder)\s*$", rest[:match.start()], re.I)]
    return list(dict.fromkeys(texts + [text for words, text in WORDS_FOR if words.search(rest)] + names(quote)))[:5]


# A rule about wording covers the agent's answers; one about commits, code or files alone does not, and "never use
# --force" is not broken by an answer that mentions it.
WORDING = re.compile(r"\b(?:say(?:ing)?|words?|wording|phrases?|terms?|prose|tone|repl(?:y|ies)|answers?)\b", re.I)
TELLS = re.compile(r"\b(?:writ(?:e|ing)|(?:start|begin|open|end) with|call(?:ing)?|us(?:e|ing) the)\b", re.I)  # with the text in quotes
PLACE = re.compile(r"\bin(?:to)? \w|\b(?:commits?|code|files?|readme|docs?|notes?|comments?|changelog|titles?|prs?|pull requests?|urls?|"
                   r"branch(?:es)?|captions?|slides?|report|paper|headings?)\b", re.I)
EVERYWHERE = re.compile(r"\b(?:prose|repl(?:y|ies)|answers?|anywhere|anything|everything|everywhere|chat|to me|for me)\b", re.I)
NOT_PROSE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`|^[^\S\n]*>[^\n]*|\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d", re.S | re.M)
REPLY_HEAD = "rumbo: your last answer used what the user ruled out:"
REPLY_TAIL = "Keep it out of this answer and the later ones. Do not send the last one again."


def covers_replies(item, text):
    said = "%s %s" % (item.get("quote") or "", item.get("scope") or "")
    if PLACE.search(said) and not EVERYWHERE.search(said):
        return False
    if not re.search(r"\w", text) or WORDING.search(said):
        return True
    quoted = re.search(r"[\"'\u201c\u2018]" + re.escape(text.strip()) + r"[.,!?]?[\"'\u201d\u2019]", said, re.I)
    return bool(quoted and TELLS.search(said))


def reply_lines(record, reply, R):
    """Lines for the prompt hook when the agent's last answer holds text that an item in force rules out of answers.
    Code, quoted lines and words in quotation marks do not count: there the text is mentioned or someone else's."""
    lines, prose = [], None
    for item, text in rules(record):
        if not covers_replies(item, text):
            continue
        prose = NOT_PROSE.sub(lambda match: " " * len(match.group()), reply) if prose is None else prose
        hits = list(pattern(text).finditer(prose))
        if hits:
            start, end = hits[0].span()
            around = " ".join(reply[max(0, start - 30):end + 30].split())
            lines.append("- %s %s%s, in %s. Their words: %s" % (
                item["id"], R._display_json(text), "" if len(hits) == 1 else " (%d times)" % len(hits),
                R._display_json(around), R._display_json(R._summary_field(item.get("quote") or "")[:200])))
    return [REPLY_HEAD] + lines[:5] + [REPLY_TAIL] if lines else []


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
