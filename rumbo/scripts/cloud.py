"""Rumbo on a computer that starts empty or runs no hooks: carry, resume, finish and doctor.

A cloud computer starts from a fresh clone, where the ignored .rumbo/ folder does not exist,
and several of them never run a plugin's hooks. carry prints the whole record as text for the
next computer's brief, resume joins such a text into the record here, and finish does by hand
what the Stop hook does.

.rumbo/shared.json keeps the record as it was when a capsule last left or arrived here, with the
history join.py needs. What differs from it now was changed on this computer since.
"""
import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import sys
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
    import tempfile  # imported here, as in _write_atomic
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


def _capsule(record_path, R, **extra):
    """The record here as capsule text (without its BEGIN and END lines), noted in shared.json as having left."""
    record, _digest = _read(record_path, R)
    history = _history(record_path, record, R)
    body = {"history": join.encode(history, record), "heard": _heard(R._read_ledger(record_path) or {}, record, R),
            "record": record}
    capsule = capture._dump_preserving(dict({"rumbo_capsule": 1, "sha256": join.digest(body)}, **extra, **body),
                                       indent=None)
    if len(capsule) > CAPSULE_LIMIT:
        raise Refused(1, "CAPSULE_TOO_LARGE: resume reads at most %d characters; hand over the record file itself"
                      % CAPSULE_LIMIT)
    _keep_shared(record_path, record, history)
    return capsule


def cmd_carry(args, R):
    print("%s\n%s%s" % (BEGIN, _capsule(args.record, R), END))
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
    return _resume(sys.stdin.read(2 * CAPSULE_LIMIT), args.record, args.prefer, R)


def _resume(text, record_path, prefer, R):
    """Join the capsule in text into the record at record_path; print what changed."""
    theirs, their_history, heard = _read_capsule(text, R)
    ours, notes = None, {"renamed": [], "review": [], "came": {row["id"]: (None, row["id"]) for row in theirs.get("items") or []}}
    if not os.path.lexists(record_path):
        os.makedirs(os.path.dirname(os.path.abspath(record_path)), mode=0o700, exist_ok=True)
        joined, history = theirs, their_history
        R._publish_new(record_path, capture._dump_preserving(joined))
        R._warn_unignored(record_path)
        print("RESUMED: %s, %s" % (_count(len(joined.get("items") or []), "item"),
                                  _count(len(joined.get("checks") or []), "check")))
    else:
        ours, file_digest = _read(record_path, R)
        joined, history, notes, text = _joined(ours, _history(record_path, ours, R), theirs, their_history, prefer, R)
        if joined == ours:
            print("UP_TO_DATE: this record already holds everything in the capsule")
        else:
            problem = capture.replace_record(record_path, file_digest, text, R)
            if problem:
                raise Refused(*problem)
            old, new = ({(kind, row["id"]): row for kind in join.ROWS for row in record.get(kind) or []}
                        for record in (ours, joined))
            print("JOINED: %d added, %d changed" % (len(set(new) - set(old)),
                                                    sum(new[key] != old[key] for key in set(new) & set(old))))
    ledger = R._read_ledger(record_path)
    receipts = dict(ledger or {})
    unheard = _receive(receipts, joined, notes, ours, theirs, heard, R)
    if ledger is not None and receipts != ledger:
        R._write_ledger(record_path, receipts)
    _keep_shared(record_path, joined, history)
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
    import subprocess  # imported here, as in _git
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
            print(_keep_start(args.record, R) or START_NOTE % (script, args.record))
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


# ------------------------------------------------------------------ the project keep
# A Claude cloud computer is reclaimed after a while, and the record goes with it. A folder that outlives the
# computer, the keep, holds a capsule of each record, so the next computer starts with what the user said.
# RUMBO_KEEP_DIR names the folder. Without it, a Claude cloud session uses the project folder that its app keeps
# between computers, when there is one. RUMBO_KEEP=off turns the keep off.
KEEP_FOLDER = "/mnt/project-files"
KEEP_SUBFOLDER = ".rumbo-keep"
KEEP_LISTED = 5
KEEP_READ = 20
KEEP_NAME = re.compile(r"\A[0-9a-f]{12}-[0-9a-f]{12}(?:-[0-9a-f]{8})?\.capsule\Z")
KEEP_OFF = ("off", "0", "no", "false")


def keep_dir(environ=None):
    """The keep folder for this computer, or None when there is none."""
    environ = os.environ if environ is None else environ
    if environ.get("RUMBO_KEEP", "").strip().lower() in KEEP_OFF:
        return None
    chosen = environ.get("RUMBO_KEEP_DIR", "").strip()
    if chosen:
        return os.path.abspath(os.path.expanduser(chosen))
    if (environ.get("CLAUDE_CODE_REMOTE") == "true" and os.path.isdir(KEEP_FOLDER)
            and os.access(KEEP_FOLDER, os.W_OK | os.X_OK)):
        return os.path.join(KEEP_FOLDER, KEEP_SUBFOLDER)
    return None


def _git(root, *args):
    import subprocess  # imported here: the prompt hook's keep note runs git only when the keep has records
    try:
        done = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _repository(root):
    """owner/name of the GitHub style repository whose top folder is root, or None."""
    top = _git(root, "rev-parse", "--show-toplevel")
    if not top or os.path.realpath(top) != os.path.realpath(root):
        return None
    url = _git(root, "config", "--get", "remote.origin.url") or ""
    parts = [part for part in re.split(r"[/:]", url.strip().rstrip("/")) if part]
    if len(parts) < 2:
        return None
    name = parts[-1][:-4] if parts[-1].lower().endswith(".git") else parts[-1]
    return ("%s/%s" % (parts[-2].rsplit("@", 1)[-1], name)).lower() if name else None


def _project(record_path, R):
    """(the keep's name for this project, whether it is a git repository). A clone of the same repository on
    another computer has the same name, as does the same folder."""
    root = R._record_project_root(record_path)
    repository = _repository(root)
    key = "repo:" + repository if repository else "path:" + os.path.realpath(root)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12], repository is not None


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def _meta_path(record_path):
    return os.path.join(os.path.dirname(os.path.abspath(record_path)), "keep.json")


def _meta(record_path):
    try:
        with open(_meta_path(record_path), encoding="utf-8") as handle:
            meta = json.load(handle)
        return meta if isinstance(meta, dict) and KEEP_NAME.match(str(meta.get("file"))) else {}
    except (OSError, ValueError):
        return {}


def _write_atomic(path, data, mode=0o600):
    import tempfile  # imported here: the prompt hook's keep note never writes
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".keep-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


def _note_meta(record_path, name, kept):
    record = _bytes(record_path) or b""
    _write_atomic(_meta_path(record_path), json.dumps(
        {"file": name, "seen": _sha(kept), "saved": _sha(record)}).encode("utf-8"))


@contextlib.contextmanager
def _locked(folder):
    """Hold the keep's lock while one session writes, where the file system has locks."""
    handle = None
    try:
        import fcntl
        handle = open(os.path.join(folder, ".lock"), "a")
        for _attempt in range(40):
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.05)
    except (ImportError, OSError):
        pass
    try:
        yield
    finally:
        if handle:
            handle.close()


def _version():
    """The version of the Claude Code plugin this script belongs to, or None."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, ".claude-plugin",
                               "plugin.json"), encoding="utf-8") as handle:
            version = json.load(handle).get("version")
        return version if isinstance(version, str) and re.fullmatch(r"\d+(?:\.\d+)*", version) else None
    except (OSError, ValueError, AttributeError):
        return None


def _older(version, than):
    try:
        return tuple(map(int, version.split("."))) < tuple(map(int, than.split(".")))
    except (AttributeError, ValueError):
        return False


def _quietly(call, *args):
    """call(*args) with its printed lines kept back; (its result, those lines)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = call(*args)
    return result, out.getvalue()


def cmd_keep(args, R):
    """Stop hook: save this record to the keep when it changed since it was last saved. Prints nothing."""
    folder = keep_dir()
    record = _bytes(args.record)
    if not folder or record is None:
        return 0
    meta = _meta(args.record)
    name = meta.get("file")
    if name and meta.get("saved") == _sha(record) and _sha(_bytes(os.path.join(folder, name)) or b"") == meta.get("seen"):
        return 0
    os.makedirs(folder, mode=0o700, exist_ok=True)
    with _locked(folder):
        if not name:
            current, _digest = _read(args.record, R)
            objective = current["objective"]
            born = "%s\n%s\n%s" % (objective.get("text"), objective.get("quote"), datetime.datetime.now().isoformat())
            name = "%s-%s.capsule" % (_project(args.record, R)[0], _sha(born.encode("utf-8"))[:12])
        path = os.path.join(folder, name)
        there = _bytes(path)
        if there is not None and _sha(there) != meta.get("seen"):
            # Another session saved this record since this one last read it: take its changes in first.
            try:
                _quietly(_resume, there.decode("utf-8"), args.record, None, R)
            except (Refused, UnicodeDecodeError):
                # Both changed the same line; keep this computer's side beside the other, for the user to settle.
                name = name[:25] + "-" + _sha(record)[:8] + ".capsule"
                path = os.path.join(folder, name)
        kept = ("%s\n%s%s\n" % (BEGIN, _capsule(args.record, R, written_by=_version(),
                                                 saved=datetime.datetime.now(datetime.timezone.utc)
                                                 .strftime("%Y-%m-%d %H:%M UTC")), END)).encode("utf-8")
        _write_atomic(path, kept)
        _note_meta(args.record, name, kept)
    return 0


def _kept(folder, project, R):
    """[(file name, record, extras)] of this project's kept records, newest first."""
    try:
        names = [name for name in os.listdir(folder) if KEEP_NAME.match(name) and name.startswith(project + "-")]
    except OSError:
        return []
    names.sort(key=lambda name: os.path.getmtime(os.path.join(folder, name)), reverse=True)
    found = []
    for name in names[:KEEP_READ]:
        text = (_bytes(os.path.join(folder, name)) or b"").decode("utf-8", "replace")
        try:
            record, _history, _heard = _read_capsule(text, R)
        except Exception:  # noqa: BLE001 - an unreadable or damaged file is left out, never a failure
            continue
        extras = {}
        with contextlib.suppress(ValueError, IndexError):
            start = text.index("{")
            extras = json.JSONDecoder().raw_decode(text, start)[0]
        found.append((name, record, {key: extras.get(key) for key in ("written_by", "saved")}))
    return found


def _restore(record_path, folder, name, R):
    """Join the kept record into the one here, and note where it came from. Its printed lines."""
    path = os.path.join(folder, name)
    kept = _bytes(path)
    if kept is None:
        raise Refused(1, "KEEP_MISSING: %s is not in %s" % (name, folder))
    code, said = _quietly(_resume, kept.decode("utf-8"), record_path, None, R)
    _note_meta(record_path, name, kept)
    return said


def _describe(record, extras):
    objective = " ".join(str(record["objective"].get("text") or "").split())
    if len(objective) > 90:
        objective = objective[:87] + "..."
    return '"%s" (%s, %s%s)' % (objective, _count(len(record.get("items") or []), "item"),
                                _count(len(record.get("checks") or []), "check"),
                                ", saved %s" % extras["saved"] if extras.get("saved") else "")


def _version_line(found):
    here = _version()
    newest = max((extras.get("written_by") for _name, _record, extras in found if extras.get("written_by")),
                 key=lambda v: tuple(map(int, v.split("."))), default=None)
    if here and newest and _older(here, newest):
        return ("rumbo: this computer runs rumbo %s, older than the %s that saved this project's records, so fixes "
                "made since are missing here." % (here, newest))
    return None


def _keep_start(record_path, R):
    """What a session starting without a record says about the keep: a restored record, a list of kept records
    to choose from, or None when the keep holds nothing for this project."""
    folder = keep_dir()
    if not folder or not os.path.isdir(folder):
        return None
    project, repository = _project(record_path, R)
    found = _kept(folder, project, R)
    if not found:
        return None
    script = os.path.abspath(R.__file__)
    lines = []
    if repository:
        name, record, extras = found[0]
        try:
            said = _restore(record_path, folder, name, R)
        except (Refused, OSError, UnicodeDecodeError) as error:
            lines.append("rumbo: this repository's kept record could not be restored: %s" % error)
        else:
            lines.append("rumbo: restored this repository's decision record from the project keep: %s." % _describe(record, extras))
            lines.extend(line for line in said.splitlines() if line.startswith(("NOT_HEARD", "REVIEW", "RENAMED")))
    else:
        lines.append("rumbo: this computer has no decision record yet. Earlier sessions in this project kept these; "
                     "if the user's request continues one, restore it before answering:")
        for number, (name, record, extras) in enumerate(found[:KEEP_LISTED], 1):
            lines.append("%d. %s" % (number, _describe(record, extras)))
            lines.append('   python3 "%s" restore --record "%s" --keep-dir "%s" --keep %s' % (script, record_path, folder, name))
        lines.append("Otherwise start a new record with init once the user sets a multi-step goal.")
    version = _version_line(found)
    if version:
        lines.append(version)
    return "\n".join(lines)


def kept_note(record_path, R):
    """One line for the no-record nudge when the keep holds records of this project, else None."""
    folder = keep_dir()
    if not folder or not os.path.isdir(folder):
        return None
    kept = [name for name in os.listdir(folder) if KEEP_NAME.match(name)]
    if not kept:
        return None  # An empty keep needs no project name, which runs git.
    project = _project(record_path, R)[0]
    count = sum(1 for name in kept if name.startswith(project + "-"))
    if not count:
        return None
    return ('rumbo: earlier sessions in this project kept %s; if this work continues one, restore it instead of '
            'starting over (python3 "%s" restore --record "%s" --keep-dir "%s" lists them).'
            % ("a decision record" if count == 1 else "%d decision records" % count, os.path.abspath(R.__file__),
               record_path, folder))


def cmd_restore(args, R):
    """Restore a kept record by name, or list this project's kept records. --keep-dir names the folder, so the
    command a hook printed works in a shell whose environment differs from the hook's."""
    folder = os.path.abspath(os.path.expanduser(args.keep_dir)) if args.keep_dir else keep_dir()
    if not folder:
        raise Refused(1, "KEEP_OFF: this computer has no keep; set RUMBO_KEEP_DIR to a folder that outlives it")
    if args.keep:
        if not KEEP_NAME.match(args.keep):
            raise Refused(1, "KEEP_NAME: pass a file name exactly as the list shows it")
        print(_restore(args.record, folder, args.keep, R).rstrip("\n"))
        return 0
    found = _kept(folder, _project(args.record, R)[0], R)
    if not found:
        print("KEEP_EMPTY: the keep holds no record for this project")
        return 0
    for number, (name, record, extras) in enumerate(found[:KEEP_LISTED], 1):
        print('%d. %s --keep-dir "%s" --keep %s' % (number, _describe(record, extras), folder, name))
    return 0


COMMANDS = {"carry": cmd_carry, "resume": cmd_resume, "finish": cmd_finish, "doctor": cmd_doctor,
            "keep": cmd_keep, "restore": cmd_restore}


def run(args, R):
    try:
        return COMMANDS[args.command](args, R)
    except Refused as error:
        print(error, file=sys.stderr if error.code == 2 else sys.stdout)
        return error.code
    except OSError as error:
        print(str(error), file=sys.stderr)
        return 2
