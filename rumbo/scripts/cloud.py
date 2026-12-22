"""Rumbo on a computer that starts empty or runs no hooks: carry, resume, finish and doctor.

A cloud computer starts from a fresh clone, where the ignored .rumbo/ folder does not exist,
and several of them never run a plugin's hooks. carry prints the whole record as text for the
next computer's brief, resume joins such a text into the record here, and finish does by hand
what the Stop hook does.

.rumbo/shared/ keeps the last copies this computer sent or received. The last ones both sides
hold are the base that tells join.py which side changed a row.
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time

import capture
import join

BEGIN = "--- rumbo capsule: a decision record from another computer; read it with record.py resume ---"
END = "--- end rumbo capsule ---"
SHARED_KEPT = 16
SHARED_NAME = re.compile(r"[0-9a-f]{16}\.json")
CAPSULE_LIMIT = 8 * 1024 * 1024
# How verified-quotes.json marks a quote that arrived in a capsule: checked against the user's
# messages on the other computer, or only reported by an agent there.
HEARD_THERE, REPORTED = "capsule", "capsule, not heard"
CHOICES = "both computers changed these: %s; run it again with --prefer here or --prefer there"
START_NOTE = """rumbo: this computer has no decision record yet. If the task's brief holds a rumbo capsule, save it here first:
python3 "%s" resume --record "%s" <<'CAPSULE'
(the capsule's lines)
CAPSULE
Without one, start a record with init once the user sets a multi-step goal."""


class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _parse(text, R):
    return R._loads(text, parse_float=capture._RawNumber)


def _read(record_path, R):
    """(record with its numbers as written, SHA-256 of the file), validated."""
    try:
        raw = R._read_record_bytes(record_path)
        faults = R.validate_record(R._decode_record(raw))
    except R.LoadError as error:
        raise Refused(2, error.code)
    if faults:
        raise Refused(1, "RECORD_INVALID: run record.py validate and fix the record first")
    return _parse(raw.decode("utf-8"), R), hashlib.sha256(raw).hexdigest()


def _shared_dir(record_path):
    folder = os.path.join(os.path.dirname(os.path.abspath(record_path)), "shared")
    if os.path.islink(folder):
        raise Refused(2, "SHARED_IS_A_LINK: %s must be a plain folder; remove the link" % folder)
    return folder


def _shared(record_path, R):
    """{name: (record, names it grew from)} for the copies this computer sent or received, newest first."""
    found = []
    try:
        with os.scandir(_shared_dir(record_path)) as entries:
            for entry in entries:
                if SHARED_NAME.fullmatch(entry.name) and entry.is_file(follow_symlinks=False):
                    found.append((entry.stat(follow_symlinks=False).st_mtime_ns, entry.name[:-5], entry.path))
    except OSError:
        return {}
    copies = {}
    for _when, name, path in sorted(found, reverse=True):
        try:
            with open(path, encoding="utf-8") as handle:
                kept = _parse(handle.read(), R)
            if join.name(kept["record"]) == name:
                copies[name] = kept["record"], kept["seen"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return copies


def _keep_shared(record_path, record, seen):
    folder = _shared_dir(record_path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    path = os.path.join(folder, join.name(record) + ".json")
    with os.fdopen(os.open(path, flags, 0o600), "w", encoding="utf-8") as handle:
        handle.write(capture._dump_preserving({"seen": seen, "record": record}))
    kept = sorted((entry.stat(follow_symlinks=False).st_mtime_ns, entry.path) for entry in os.scandir(folder)
                  if SHARED_NAME.fullmatch(entry.name) and entry.is_file(follow_symlinks=False))
    for _when, old in kept[:-SHARED_KEPT]:
        os.unlink(old)


def _quoted(record, R):
    """(ledger keys (full, core), row, item id or None for the objective) of every quote."""
    for path, _quote in R._quote_paths(record):
        item = None if path == "objective.quote" else record["items"][int(path[6:path.index("]")])]
        yield R._fingerprints(record, path), item or record["objective"], item and item["id"]


def _words(row):
    return row.get("quote"), row.get("text"), row.get("scope")


def _found(entry):
    return entry is not None and entry.get("session") != REPORTED


def _heard(record_path, record, R):
    """{"objective": level, "items": {id: level}} for the quotes a Stop gate, here or on an earlier computer,
    found in the user's messages: "full" with the status they have now, "core" for only the words, else None."""
    ledger = R._read_ledger(record_path) or {}
    heard = {"objective": None, "items": {}}
    for (full, core), _row, item_id in _quoted(record, R):
        level = "full" if _found(ledger.get(full)) else "core" if _found(ledger.get(core)) else None
        if item_id is None:
            heard["objective"] = level
        else:
            heard["items"][item_id] = level
    return heard


def _unheard(record, heard, joined):
    """Names, with their ids in joined, of the quotes of record not heard as the Stop gate needs them:
    a decision in force with its status, anything else by its words."""
    now = {_words(row): row["id"] for row in joined.get("items") or []}
    dropping = {check.get("dropped_by") for check in record.get("checks") or []} - {None}
    unheard = [] if heard["objective"] else ["objective"]
    for row in record.get("items") or []:
        in_force = row["status"] in ("commitment", "authorized") or (row["status"] == "rejected" and row["id"] in dropping)
        if heard["items"].get(row["id"]) not in (("full",) if in_force else ("full", "core")):
            unheard.append(now.get(_words(row), row["id"]))
    return unheard


def _standing(record_path, record, R):
    """For each quote's words here: its status and its (full, core) ledger entries."""
    ledger = R._read_ledger(record_path) or {}
    return {_words(row): (row.get("status"), [ledger.get(key) for key in keys]) for keys, row, _id in _quoted(record, R)}


def _carry_ledger(record_path, record, before, received, heard, R):
    """Enter the quotes that arrived with a capsule, so the Stop gate here does not look for them in a
    transcript that never held them. A quote known here that no hook heard, or its promotion on the
    other computer, gets no entry: it still needs the user's words."""
    ledger = R._read_ledger(record_path)
    if ledger is None:
        return
    today = datetime.date.today().isoformat()
    arrived = {}
    for _keys, row, item_id in _quoted(received, R):
        level = heard["items"].get(item_id) if item_id is not None else heard["objective"]
        arrived[_words(row)] = (row.get("status"), [{"session": HEARD_THERE if found else REPORTED, "seen": today}
                                                    for found in (level == "full", level is not None)])
    for keys, row, _id in _quoted(record, R):
        sides = [side[_words(row)] for side in (before, arrived) if _words(row) in side]
        for at, key in enumerate(keys):
            entries = [None if at == 0 and status != row.get("status") else found[at] for status, found in sides]
            entry = next(filter(_found, entries), entries[0] if entries else None)
            if entry:
                ledger[key] = entry
    R._write_ledger(record_path, ledger)


def _count(number, noun):
    return "%d %s%s" % (number, noun, "" if number == 1 else "s")


def cmd_carry(args, R):
    record, _digest = _read(args.record, R)
    seen = join.history(_shared(args.record, R))
    body = {"seen": seen, "heard": _heard(args.record, record, R), "record": record}
    capsule = dict({"rumbo_capsule": 1, "sha256": join.digest(body)}, **body)
    _keep_shared(args.record, record, seen)
    print("%s\n%s\n%s" % (BEGIN, capture._dump_preserving(capsule, indent=None).rstrip("\n"), END))
    print("rumbo: this holds the user's exact words. Put it only in the next session's own brief or in the reply "
          "to the user, never in a public place such as a pull request.", file=sys.stderr)
    return 0


def _read_capsule(text, R):
    text = text[text.rfind(BEGIN) + len(BEGIN):] if BEGIN in text else text
    text = text.split(END, 1)[0]
    try:
        capsule = _parse(text[text.index("{"):text.rindex("}") + 1], R)
        body = {field: capsule[field] for field in ("seen", "heard", "record")}
        levels = [body["heard"]["objective"], *body["heard"]["items"].values()]
        if capsule["rumbo_capsule"] != 1 or not isinstance(body["seen"], list) or set(levels) - {"full", "core", None}:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Refused(1, "CAPSULE_UNREADABLE: pass every line that record.py carry printed, unchanged")
    if join.digest(body) != capsule["sha256"]:
        raise Refused(1, "CAPSULE_CHANGED: its words no longer match its SHA-256; ask for a fresh copy of the capsule")
    record = body["record"]
    faults = R.validate_record(R._decode_record(capture._dump_preserving(record).encode("utf-8")))
    if faults:
        raise Refused(1, "\n".join(["CAPSULE_INVALID: the record inside does not validate"] + faults[:5]))
    return record, [name for name in body["seen"] if isinstance(name, str)], body["heard"]


def _write_joined(record_path, ours, joined, file_digest, R):
    text = capture._dump_preserving(joined)
    faults = R.validate_record(R._decode_record(text.encode("utf-8")))
    if faults:
        raise Refused(1, "\n".join(["JOIN_INVALID: nothing was written; joined, the two records break a rule"]
                                   + faults[:5]))
    problem = capture.replace_record(record_path, file_digest, text, R)
    if problem:
        raise Refused(*problem)
    old = {row["id"]: row for kind in join.ROWS for row in ours.get(kind) or []}
    new = {row["id"]: row for kind in join.ROWS for row in joined.get(kind) or []}
    print("JOINED: %d added, %d changed" % (len(set(new) - set(old)),
                                            sum(new[key] != old[key] for key in set(new) & set(old))))


def cmd_resume(args, R):
    _shared_dir(args.record)
    theirs, seen, heard = _read_capsule(sys.stdin.read(CAPSULE_LIMIT), R)
    notes = {"renamed": [], "review": []}
    if not os.path.lexists(args.record):
        os.makedirs(os.path.dirname(os.path.abspath(args.record)), mode=0o700, exist_ok=True)
        before, joined = {}, theirs
        R._publish_new(args.record, capture._dump_preserving(joined))
        R._warn_unignored(args.record)
        print("RESUMED: %s, %s" % (_count(len(joined.get("items") or []), "item"),
                                  _count(len(joined.get("checks") or []), "check")))
    else:
        ours, file_digest = _read(args.record, R)
        before = _standing(args.record, ours, R)
        copies = _shared(args.record, R)
        copies.setdefault(join.name(ours), (ours, join.history(copies)))
        joined = ours
        known = join.name(theirs) in join.history(copies)
        if not known or not join.holds(ours, theirs):
            base = theirs if known else join.common(copies, seen)
            try:
                joined, notes = join.join(ours, theirs, base, args.prefer)
            except join.Unsettled as error:
                raise Refused(1, "JOIN_UNSETTLED: " + CHOICES % ", ".join(error.lines))
        if joined == ours:
            notes["review"] = []
            print("UP_TO_DATE: this record already holds everything in the capsule")
        else:
            _write_joined(args.record, ours, joined, file_digest, R)
    _keep_shared(args.record, theirs, seen)
    _carry_ledger(args.record, joined, before, theirs, heard, R)
    for _kind, side, old_id, new_id in notes["renamed"]:
        print("RENAMED: %s from this computer is now %s" % (old_id, new_id) if side == "here"
              else "RENAMED: %s from the other computer is now %s" % (old_id, new_id))
    unheard = _unheard(theirs, heard, joined)
    if unheard:
        print("NOT_HEARD: an agent reported these quotes and no hook found them in the user's messages: %s. Before a step "
              "that is hard to undo, confirm such an approval with the user" % ", ".join(unheard))
    for line in notes["review"]:
        print("REVIEW %s" % line)
    return 1 if notes["review"] else 0


def cmd_finish(args, R):
    """What the Stop hook checks, for an agent on a computer that runs no hooks."""
    reply = sys.stdin.read()
    try:
        record = R.load_record(args.record)
    except R.LoadError as error:
        raise Refused(2, error.code)
    faults = R.validate_record(record)
    if faults:
        raise Refused(1, "\n".join(faults))
    parts, ids = R.record_problems(record)
    _in_full, stated = R._stated(record, reply)
    unsaid = [part for part, check_id in zip(parts, ids) if check_id not in stated]
    unsaid += R.outcome_stop_lines(record, R._record_project_root(args.record))
    for part in unsaid:
        print(part)
    if unsaid:
        print("NOT_FINISHED: the reply does not state the lines above. State each one plainly with its values, or fix "
              "the record from the user's words, then run finish again")
        return 1
    print("FINISH_OK: every open problem is in the reply. Quotes were not checked against the user's messages")
    return 0


def _git_keeps(record_path):
    """Whether git tracks the record, or None when git cannot say."""
    folder = os.path.dirname(os.path.abspath(record_path))
    try:
        inside = subprocess.run(["git", "-C", folder, "rev-parse"], capture_output=True, timeout=10)
        if inside.returncode:
            return None
        return subprocess.run(["git", "-C", folder, "ls-files", "--error-unmatch", os.path.basename(record_path)],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None


def _last_hook(R):
    """Epoch seconds of the last hook run logged on this computer, or None."""
    log = R._activity_log()
    directory = log.log_dir()
    events = log.read_events(directory) if directory else []
    return max((row["t"] for row in events if row.get("hook") in ("show", "pre_write", "stop")), default=None)


def cmd_doctor(args, R):
    """Say whether Rumbo works on this computer and what the agent has to run itself."""
    script = os.path.abspath(R.__file__)
    if args.brief:
        if not os.path.lexists(args.record):
            print(START_NOTE % (script, args.record))
        return 0
    faulty = False
    print("computer: %s, Python %s" % ("Claude Code cloud session" if os.environ.get("CLAUDE_CODE_REMOTE") == "true"
                                      else sys.platform, sys.version.split()[0]))
    try:
        R._schedule_engine()
        print("schedule engine: ok")
    except R.ScheduleFault as fault:
        faulty = True
        print("schedule engine: %s" % fault)
    exists = os.path.lexists(args.record)
    if exists:
        try:
            record, _digest = _read(args.record, R)
            print("record: %s, %s" % (_count(len(record.get("items") or []), "item"),
                                      _count(len(record.get("checks") or []), "check")))
        except Refused as error:
            faulty = True
            print("record: %s" % error)
        if _git_keeps(args.record) is False:
            print("kept by git: no, so a fresh clone starts without it; run carry when the work moves to another computer")
    else:
        print("record: none at %s" % args.record)
    last = _last_hook(R)
    if last is None:
        print("hooks: none has run on this computer, so run show and finish yourself")
    else:
        print("hooks: last ran %d minutes ago on this computer" % max(0, (time.time() - last) // 60))
    if not exists:
        print(START_NOTE % (script, args.record))
    elif last is None:
        print('before each answer: python3 "%s" show --record "%s"' % (script, args.record))
        print('before finishing: python3 "%s" finish --record "%s", with the reply on stdin' % (script, args.record))
    return 1 if faulty else 0


COMMANDS = {"carry": cmd_carry, "resume": cmd_resume, "finish": cmd_finish, "doctor": cmd_doctor}


def run(args, R):
    try:
        return COMMANDS[args.command](args, R)
    except Refused as error:
        print(error, file=sys.stderr if error.code == 2 else sys.stdout)
        return error.code
    except OSError as error:
        print(str(error), file=sys.stderr)
        return 2
