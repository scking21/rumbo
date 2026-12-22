"""Rumbo on a computer that starts empty or runs no hooks: carry, resume, finish and doctor.

A cloud computer starts from a fresh clone, where the ignored .rumbo/ folder does not exist,
and several of them never run a plugin's hooks. carry prints the whole record as text for the
next computer's brief, resume joins such a text into the record here, and finish does by hand
what the Stop hook does.

.rumbo/shared.json keeps the record as it was when a capsule last left or arrived here, with the
history join.py needs. What differs from it now was changed on this computer since.
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

import capture
import join

BEGIN = "--- rumbo capsule: a decision record from another computer; read it with record.py resume ---"
END = "--- end rumbo capsule ---"
CAPSULE_LIMIT = 8 * 1024 * 1024
# How verified-quotes.json marks a quote that a hook on another computer found in the user's messages.
HEARD_THERE = "capsule"
OBJECTIVE = ""  # stands for the objective among item ids, which are never empty
# The receipts each level of "heard" stands for, first the one that shows it. core: the quote's words; full: those
# words with the item's present status; whole: those words as a whole message, which a source_check needs.
LEVELS = {None: (), "core": ("core",), "full": ("full", "core"), "whole": ("whole:full", "whole:core", "full", "core")}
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


def _say(line):
    """Print one line, whatever characters the record's ids hold."""
    print("".join(char if char.isprintable() else json.dumps(char)[1:-1] for char in line))


def _shared_path(record_path):
    return os.path.join(os.path.dirname(os.path.abspath(record_path)), "shared.json")


def _history(record_path, record, R):
    """The history of the record here, with one edit for what changed since the last capsule."""
    try:
        with open(_shared_path(record_path), encoding="utf-8") as handle:
            kept = _parse(handle.read(), R)
        return join.grown(record, kept["record"], join.decode(kept["history"], kept["record"]))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return join.grown(record)


def _keep_shared(record_path, record, history):
    path = _shared_path(record_path)
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".shared-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(capture._dump_preserving({"history": join.encode(history, record), "record": record}, indent=None))
        os.replace(temp, path)
    except OSError:
        os.unlink(temp)
        raise


def _quotes(record, R):
    """{item id, or OBJECTIVE: (its row, {receipt: ledger key})} of every quote."""
    quotes = {}
    for path, _quote in R._quote_paths(record):
        item = None if path == "objective.quote" else record["items"][int(path[6:path.index("]")])]
        full, core = R._fingerprints(record, path)
        quotes[item["id"] if item else OBJECTIVE] = item or record["objective"], {
            "full": full, "core": core, "whole:full": "whole:" + full, "whole:core": "whole:" + core}
    return quotes


def _heard(ledger, record, R):
    """{item id, or OBJECTIVE: level} for what a Stop gate, here or on an earlier computer, found in the user's
    messages."""
    heard = {}
    for item_id, (_row, keys) in _quotes(record, R).items():
        heard[item_id] = next((level for level in ("whole", "full", "core")
                               if R._found_in_messages(ledger.get(keys[LEVELS[level][0]]))), None)
    return heard


def _receive(ledger, joined, notes, ours, theirs, heard, R):
    """Enter in ledger the quotes that a capsule brought, so the Stop gate here does not look for them in a
    transcript that never held them, and return the names of those no hook found in the user's messages.

    An item new to this computer is entered as reported. One known here whose words or status changed
    elsewhere is not, unless a hook there heard it: it still needs the user's words."""
    today = datetime.date.today().isoformat()
    here, there = _quotes(ours, R) if ours else {}, _quotes(theirs, R)
    outcomes = {(side, old_id): new_id for kind, side, old_id, new_id in notes["renamed"] if kind == "outcomes"}
    source_checked = {spec[key] for outcome in joined.get("outcomes") or [] if outcome["status"] == "verified"
                      for spec in [outcome.get("source_check") or {}] for key in join.SOURCE_LINKS if key in spec}
    dropping = {check.get("dropped_by") for check in joined.get("checks") or []}
    unheard = []
    for item_id, (row, keys) in _quotes(joined, R).items():
        our_id, their_id = notes["came"].get(item_id, (OBJECTIVE, OBJECTIVE))
        sides = []
        if our_id in here:
            our_row, our_keys = here[our_id]
            sides.append(("here", our_row, {receipt: ledger.get(key) for receipt, key in our_keys.items()}))
        if their_id is not None:
            entries = {receipt: {"session": HEARD_THERE, "seen": today} for receipt in LEVELS[heard.get(their_id)]}
            if not sides:
                entries = dict(dict.fromkeys(LEVELS["full"], {"session": R.REPORTED, "seen": today}), **entries)
            sides.append(("there", there[their_id][0], entries))
        for receipt, key in keys.items():
            held = [entries.get(receipt) for side, was, entries in sides
                    if (was.get("quote"), was.get("text")) == (row.get("quote"), row.get("text"))
                    and outcomes.get((side, was.get("scope")), was.get("scope")) == row.get("scope")
                    and ("full" not in receipt or was.get("status") == row.get("status"))]
            entry = next(filter(R._found_in_messages, held), next(filter(None, held), None))
            if entry:
                ledger[key] = entry
        in_force = row.get("status") in ("commitment", "authorized") or row.get("status") == "rejected" and item_id in dropping
        needed = ("whole:" if item_id in source_checked else "") + ("full" if in_force else "core")
        if their_id is not None and not R._found_in_messages(ledger.get(keys[needed])):
            unheard.append(item_id or "objective")
    return unheard


def _count(number, noun):
    return "%d %s%s" % (number, noun, "" if number == 1 else "s")


def cmd_carry(args, R):
    record, _digest = _read(args.record, R)
    history = _history(args.record, record, R)
    body = {"history": join.encode(history, record), "heard": _heard(R._read_ledger(args.record) or {}, record, R),
            "record": record}
    capsule = capture._dump_preserving(dict({"rumbo_capsule": 1, "sha256": join.digest(body)}, **body), indent=None)
    if len(capsule) > CAPSULE_LIMIT:
        raise Refused(1, "CAPSULE_TOO_LARGE: resume reads at most %d characters; hand over the record file itself"
                      % CAPSULE_LIMIT)
    _keep_shared(args.record, record, history)
    print("%s\n%s%s" % (BEGIN, capsule, END))
    print("rumbo: this holds the user's exact words. Put it only in the next session's own brief or in the reply "
          "to the user, never in a public place such as a pull request.", file=sys.stderr)
    return 0


def _read_capsule(text, R):
    """(record, its history, what was heard) from the last capsule in text."""
    starts = [match.end() for match in re.finditer("^[ \t>]*" + re.escape(BEGIN), text, re.MULTILINE)]
    try:
        start = text.index("{", starts[-1] if starts else 0)
        _value, end = json.JSONDecoder().raw_decode(text, start)
        capsule = _parse(text[start:end], R)
        body = {field: capsule[field] for field in ("history", "heard", "record")}
        if capsule["rumbo_capsule"] != 1 or not set(body["heard"].values()) <= set(LEVELS):
            raise ValueError
        told = capsule["sha256"]
        raw = capture._dump_preserving(body["record"]).encode("utf-8")
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise Refused(1, "CAPSULE_UNREADABLE: pass every line that record.py carry printed, unchanged")
    if join.digest(body) != told:
        raise Refused(1, "CAPSULE_CHANGED: its words no longer match its SHA-256; ask for a fresh copy of the capsule")
    faults = R.validate_record(R._decode_record(raw))
    if faults:
        raise Refused(1, "\n".join(["CAPSULE_INVALID: the record inside does not validate"] + faults[:5]))
    try:
        return body["record"], join.decode(body["history"], body["record"]), body["heard"]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Refused(1, "CAPSULE_INVALID: the history inside does not fit its record")


def _joined(ours, our_history, theirs, their_history, prefer, R):
    """(joined record, history, notes, its text), or Refused with nothing written."""
    other = {"here": "there", "there": "here"}.get(prefer)
    for whole in (False, True) if prefer else (False,):
        try:
            joined, history, notes = join.join(ours, our_history, theirs, their_history, prefer, whole)
        except join.Unsettled as error:
            raise Refused(1, "JOIN_UNSETTLED: both computers changed these: %s; run it again with --prefer here or "
                             "--prefer there" % ", ".join(error.lines))
        text = capture._dump_preserving(joined)
        faults = R.validate_record(R._decode_record(text.encode("utf-8")))
        if not faults:
            return joined, history, notes, text
    raise Refused(1, "\n".join(
        ["JOIN_INVALID: nothing was written; joined, the two records break a rule. Run it again with --prefer %s"
         % (other or "here or --prefer there")] + faults[:5]))


def cmd_resume(args, R):
    theirs, their_history, heard = _read_capsule(sys.stdin.read(2 * CAPSULE_LIMIT), R)
    ours, notes = None, {"renamed": [], "review": [], "came": {row["id"]: (None, row["id"]) for row in theirs.get("items") or []}}
    if not os.path.lexists(args.record):
        os.makedirs(os.path.dirname(os.path.abspath(args.record)), mode=0o700, exist_ok=True)
        joined, history = theirs, their_history
        R._publish_new(args.record, capture._dump_preserving(joined))
        R._warn_unignored(args.record)
        print("RESUMED: %s, %s" % (_count(len(joined.get("items") or []), "item"),
                                  _count(len(joined.get("checks") or []), "check")))
    else:
        ours, file_digest = _read(args.record, R)
        joined, history, notes, text = _joined(ours, _history(args.record, ours, R), theirs, their_history, args.prefer, R)
        if joined == ours:
            print("UP_TO_DATE: this record already holds everything in the capsule")
        else:
            problem = capture.replace_record(args.record, file_digest, text, R)
            if problem:
                raise Refused(*problem)
            old, new = ({(kind, row["id"]): row for kind in join.ROWS for row in record.get(kind) or []}
                        for record in (ours, joined))
            print("JOINED: %d added, %d changed" % (len(set(new) - set(old)),
                                                    sum(new[key] != old[key] for key in set(new) & set(old))))
    ledger = R._read_ledger(args.record)
    receipts = dict(ledger or {})
    unheard = _receive(receipts, joined, notes, ours, theirs, heard, R)
    if ledger is not None and receipts != ledger:
        R._write_ledger(args.record, receipts)
    _keep_shared(args.record, joined, history)
    for _kind, side, old_id, new_id in notes["renamed"]:
        _say("RENAMED: %s from %s computer is now %s" % (old_id, "this" if side == "here" else "the other", new_id))
    if unheard:
        _say("NOT_HEARD: an agent reported these quotes and no hook found them in the user's messages: %s. Before a step "
             "that is hard to undo, confirm such an approval with the user" % ", ".join(unheard))
    for line in notes["review"]:
        _say("REVIEW %s" % line)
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
    """Epoch seconds of the last run on this computer that a hook made, which names its session, or None."""
    log = R._activity_log()
    directory = log.log_dir()
    events = log.read_events(directory) if directory else []
    return max((row["t"] for row in events if row.get("hook") in ("show", "pre_write", "stop")
                and row.get("sid") != log.NO_SESSION), default=None)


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
