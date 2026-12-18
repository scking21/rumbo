"""A local, metadata-only log of what Rumbo's hooks did and what happened next.

Rumbo's hooks run silent and the desktop app redacts their summaries, so
nothing else can say whether a hold or a block earned its interruption. Each
hook run appends one line: which hook, what it did, how long it took, how many
bytes it printed. The next hook run of the same session appends how the
earlier hold or block turned out. `report` counts those; `label` records a
person's verdict on one event so the report can show how often its proxies
agree.

The log holds hashes (truncated sha256 of the session id, the target path,
the written content and the record file), counts, codes, milliseconds and
bytes. It holds no prompt, reply, item text, path or file content.
Nothing leaves the machine. RUMBO_LOG=0 turns it off.

Event line:    {"v":1,"id","t","sid","hook","act","ms","b","rec"[,"tgt","chash"]}
Outcome line:  {"v":1,"hook":"outcome","of":<event id>,"out","lag_s","t"}
Label line:    {"v":1,"hook":"label","of":<event id>,"lab":"useful"|"noise","t"}

hook is show, pre_write, stop or check. act is inject or silent (show),
silent, context or hold (pre_write), pass, block, repeat or late (stop), run
(check). out is rewrote_changed, rewrote_same or wrote_elsewhere for a hold,
record_changed, reply_named or no_change for a block. An event with no outcome
line is unresolved and is left out of every rate.
"""
import hashlib
import io
import json
import math
import os
import sys
import time

LOG_NAME = "events.jsonl"
MAX_BYTES = 1000000
KEEP_DAYS = 90
PENDING_LIMIT = 4
REPEAT_SECONDS = 60
SAMPLE = 5
HEAD = 240

HOOK_NAMES = {"show": "show", "pre-write": "pre_write", "stop-gate": "stop", "check": "check"}
HOLD_OUTCOMES = ("rewrote_changed", "rewrote_same", "wrote_elsewhere")
BLOCK_OUTCOMES = ("record_changed", "reply_named", "no_change")
BLOCK_ACTS = ("block", "repeat", "late")
USEFUL_OUTCOMES = ("rewrote_changed", "record_changed", "reply_named")
NOISE_OUTCOMES = ("rewrote_same", "no_change")


def enabled():
    return os.environ.get("RUMBO_LOG") != "0"


def log_dir():
    """RUMBO_LOG_DIR, else CLAUDE_PLUGIN_DATA, else ~/.rumbo/log; None unless absolute."""
    directory = os.environ.get("RUMBO_LOG_DIR") or os.environ.get("CLAUDE_PLUGIN_DATA")
    if not directory:
        directory = os.path.join(os.path.expanduser("~"), ".rumbo", "log")
    return directory if os.path.isabs(directory) else None


def _hash(value, length=8):
    if isinstance(value, str):
        value = value.encode("utf-8", "replace")
    return hashlib.sha256(value).hexdigest()[:length]


class _Tee:
    """Passes writes through unchanged and counts them."""

    def __init__(self, stream):
        self._stream = stream
        self.size = 0
        self.head = ""

    def write(self, text):
        if len(self.head) < HEAD:
            self.head += text[:HEAD - len(self.head)]
        self.size += len(text.encode("utf-8", "replace"))
        return self._stream.write(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)


def observed(host, args, run):
    """run() with its output counted and its timing logged; run's result, output and exceptions pass through."""
    try:
        state = _begin(host, args)
    except Exception:
        return run()
    try:
        return run()
    finally:
        sys.stdout = state["stdout"]
        sys.stdin = state["stdin"]
        try:
            _finish(host, args, state)
        except Exception:
            pass


def _begin(host, args):
    host._TRACE.clear()
    stdin, payload = sys.stdin, {}
    if args.command != "check":
        try:
            if not stdin.isatty():
                raw = stdin.read()
                sys.stdin = io.StringIO(raw)
                loaded = json.loads(raw)
                payload = loaded if isinstance(loaded, dict) else {}
        except Exception:
            payload = {}
    state = {"stdin": stdin, "stdout": sys.stdout, "payload": payload, "start": time.perf_counter(),
             "rec": _record_hash(args.record)}
    sys.stdout = state["tee"] = _Tee(sys.stdout)
    return state


def _record_hash(path):
    try:
        with open(path, "rb") as handle:
            return _hash(handle.read())
    except OSError:
        return None


def _write_target(host, payload):
    """(hash of the real target path, hash of the text the write puts there), or (None, None)."""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None, None
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    path = None
    if isinstance(target, str) and target:
        cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else os.getcwd()
        path = _hash(os.path.realpath(os.path.join(cwd, target)))
    written = host._written_text(tool_input)
    return path, _hash(written) if written is not None else None


def _act(command, tee, trace):
    head = tee.head
    if command == "show":
        return "inject" if tee.size else "silent"
    if command == "pre-write":
        if '"permissionDecision": "deny"' in head:
            return "hold"
        return "context" if '"additionalContext"' in head else "silent"
    if command == "stop-gate":
        return trace.get("act", "block") if '"decision": "block"' in head else "pass"
    return "run"


def _finish(host, args, state):
    hook = HOOK_NAMES[args.command]
    millis = round((time.perf_counter() - state["start"]) * 1000, 1)
    now = round(time.time(), 3)
    payload, tee = state["payload"], state["tee"]
    session = payload.get("session_id")
    session = session if isinstance(session, str) and session else None
    sid = _hash(session, 12) if session else "-"
    event = {"v": 1, "id": _hash("%s%r%s" % (sid, now, hook)), "t": now, "sid": sid, "hook": hook,
             "act": _act(args.command, tee, host._TRACE), "ms": millis, "b": tee.size, "rec": state["rec"]}
    if hook == "pre_write":
        event["tgt"], event["chash"] = _write_target(host, payload)
    lines = [event]
    if hook in ("pre_write", "stop"):
        pending_path = host._marker_path(session, ".pending")
        if pending_path:
            lines += _resolve(host, pending_path, event, bool(host._TRACE.get("stated")))
    _append(host, lines, now)


def _resolve(host, pending_path, event, stated):
    """Outcome lines for the earlier holds or blocks this run answers; saves what is still open."""
    try:
        with host._open_marker(pending_path) as handle:
            pending = json.load(handle)
    except (OSError, ValueError):
        pending = []
    pending = pending if isinstance(pending, list) else []
    outcomes, keep = [], []
    for entry in pending:
        if not isinstance(entry, dict) or entry.get("hook") != event["hook"]:
            keep.append(entry)
            continue
        if event["hook"] == "pre_write":
            if entry.get("tgt") != event.get("tgt"):
                out = "wrote_elsewhere"
            else:
                out = "rewrote_same" if entry.get("chash") == event.get("chash") else "rewrote_changed"
        elif entry.get("rec") != event["rec"]:
            out = "record_changed"
        else:
            out = "reply_named" if stated else "no_change"
        outcomes.append({"v": 1, "hook": "outcome", "of": entry.get("id"), "out": out,
                         "lag_s": round(event["t"] - entry.get("t", event["t"]), 1), "t": event["t"]})
    if event["act"] == "hold":
        keep.append({"id": event["id"], "hook": "pre_write", "t": event["t"], "tgt": event.get("tgt"),
                     "chash": event.get("chash")})
    elif event["act"] in BLOCK_ACTS:
        keep.append({"id": event["id"], "hook": "stop", "t": event["t"], "rec": event["rec"]})
    keep = keep[-PENDING_LIMIT:]
    if keep != pending:
        try:
            with host._open_marker(pending_path, "w") as handle:
                json.dump(keep, handle)
        except OSError:
            pass
    return outcomes


def _append(host, lines, now):
    directory = log_dir()
    if not directory:
        return
    path = os.path.join(directory, LOG_NAME)
    try:
        _rotate(directory, path, now)
    except OSError:
        pass
    text = "".join(json.dumps(line, separators=(",", ":")) + "\n" for line in lines)
    with host._open_marker(path, "a+") as handle:
        handle.write(text)


def _rotate(directory, path, now):
    if os.lstat(path).st_size < MAX_BYTES:
        return
    os.replace(path, "%s.%d" % (path, int(now)))
    cutoff = now - KEEP_DAYS * 86400
    for name in os.listdir(directory):
        if name.startswith(LOG_NAME + "."):
            old = os.path.join(directory, name)
            if os.lstat(old).st_mtime < cutoff:
                os.unlink(old)


# ------------------------------------------------------------------ report


def read_events(directory):
    """Every parsable line of the log and its rotated files, oldest first."""
    events = []
    try:
        names = [name for name in os.listdir(directory) if name == LOG_NAME or name.startswith(LOG_NAME + ".")]
    except OSError:
        return events
    for name in names:
        try:
            with open(os.path.join(directory, name), encoding="utf-8") as handle:
                for line in handle:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict) and isinstance(row.get("t"), (int, float)):
                        events.append(row)
        except OSError:
            continue
    events.sort(key=lambda row: row["t"])
    return events


def _timing(rows):
    millis = sorted(row["ms"] for row in rows if isinstance(row.get("ms"), (int, float)))
    if not millis:
        return None, None
    middle = len(millis) // 2
    median = millis[middle] if len(millis) % 2 else (millis[middle - 1] + millis[middle]) / 2
    return round(median, 1), round(millis[max(0, math.ceil(len(millis) * 0.95) - 1)], 1)


def _shares(outcomes, kinds):
    total = len(outcomes)
    return {kind: (outcomes.count(kind) / total if total else None) for kind in kinds}


def _within_repeat(blocks):
    """Block events that came within REPEAT_SECONDS of the session's previous block."""
    last, repeated = {}, []
    for row in blocks:
        previous = last.get(row.get("sid"))
        if previous is not None and row["t"] - previous <= REPEAT_SECONDS:
            repeated.append(row)
        last[row.get("sid")] = row["t"]
    return repeated


def _unchanged_injections(injections):
    """Injections whose record bytes match the session's previous injection, and how many had a previous one."""
    last, unchanged, compared = {}, [], 0
    for row in injections:
        sid = row.get("sid")
        if sid in last:
            compared += 1
            if row.get("rec") is not None and row.get("rec") == last[sid]:
                unchanged.append(row)
        last[sid] = row.get("rec")
    return unchanged, compared


def build_report(events, days, now):
    since = now - days * 86400
    outcome = {row["of"]: row["out"] for row in events if row.get("hook") == "outcome"}
    label = {row["of"]: row["lab"] for row in events if row.get("hook") == "label"}
    names = ("show", "pre_write", "stop", "check")
    by_hook = {name: [row for row in events if row["t"] >= since and row.get("hook") == name] for name in names}

    hooks = {}
    for name, rows in by_hook.items():
        median, p95 = _timing(rows)
        size = sum(row.get("b") or 0 for row in rows)
        hooks[name] = {"runs": len(rows), "median_ms": median, "p95_ms": p95, "bytes": size,
                       "tokens_inferred": size // 4}

    holds = [row for row in by_hook["pre_write"] if row.get("act") == "hold"]
    held = [outcome[row["id"]] for row in holds if row["id"] in outcome]
    blocks = [row for row in by_hook["stop"] if row.get("act") in BLOCK_ACTS]
    blocked = [outcome[row["id"]] for row in blocks if row["id"] in outcome]
    repeated = _within_repeat(blocks)
    injections = [row for row in by_hook["show"] if row.get("act") == "inject"]
    unchanged, compared = _unchanged_injections(injections)
    sessions = len({row.get("sid") for row in injections})

    sections = {
        "pre_write": {"silent": sum(1 for row in by_hook["pre_write"] if row.get("act") == "silent"),
                      "context": sum(1 for row in by_hook["pre_write"] if row.get("act") == "context"),
                      "holds": len(holds), "holds_resolved": len(held),
                      "outcome_shares": _shares(held, HOLD_OUTCOMES)},
        "stop": {"passes": sum(1 for row in by_hook["stop"] if row.get("act") == "pass"),
                 "blocks": len(blocks), "blocks_resolved": len(blocked),
                 "by_act": {act: sum(1 for row in blocks if row["act"] == act) for act in BLOCK_ACTS},
                 "outcome_shares": _shares(blocked, BLOCK_OUTCOMES),
                 "repeats_within_60s": len(repeated)},
        "show": {"injections": len(injections), "sessions": sessions,
                 "per_session": round(len(injections) / sessions, 1) if sessions else None,
                 "compared_with_previous": compared, "record_unchanged": len(unchanged),
                 "unchanged_share": len(unchanged) / compared if compared else None},
        "check": {"runs": len(by_hook["check"])},
    }

    candidates = [
        ("a write was held, then the same content was written again", "pre_write",
         [row for row in holds if outcome.get(row["id"]) == "rewrote_same"]),
        ("a stop was blocked and nothing changed or was named afterwards", "stop",
         [row for row in blocks if outcome.get(row["id"]) == "no_change"]),
        ("a stop was blocked again within %d s of the last block in that session" % REPEAT_SECONDS, "stop", repeated),
        ("the record was injected again with no change since the last injection", "show", unchanged),
    ]
    signals = []
    for text, hook, rows in candidates:
        if rows:
            fresh = [row["id"] for row in reversed(rows) if row["id"] not in label]
            signals.append({"signal": text, "hook": hook, "events": len(rows), "label": fresh[:SAMPLE]})

    verdicts = {}
    for row in holds + blocks:
        if outcome.get(row["id"]) in USEFUL_OUTCOMES:
            verdicts[row["id"]] = "useful"
        elif outcome.get(row["id"]) in NOISE_OUTCOMES:
            verdicts[row["id"]] = "noise"
    for row in unchanged:
        verdicts[row["id"]] = "noise"
    judged = [(verdicts[key], lab) for key, lab in label.items() if key in verdicts]
    agreement = {"labels": len(label), "with_proxy": len(judged),
                 "agree": sum(1 for proxy, lab in judged if proxy == lab)}
    return {"days": days, "hooks": hooks, "sections": sections, "noise_signals": signals,
            "label_agreement": agreement}


def _pct(value):
    return "n/a" if value is None else "%d%%" % round(value * 100)


def _shares_text(shares):
    return ", ".join("%s %s" % (kind, _pct(share)) for kind, share in shares.items())


def render(report, directory):
    hooks, sections = report["hooks"], report["sections"]
    out = ["Rumbo activity, last %d days (log: %s)" % (report["days"], directory)]
    for name in ("show", "pre_write", "stop", "check"):
        row = hooks[name]
        timing = ("median %s ms, p95 %s ms" % (row["median_ms"], row["p95_ms"])
                  if row["median_ms"] is not None else "no timing")
        out.append("%s: %d runs, %s, %d bytes printed (about %d tokens, inferred)" %
                   (name, row["runs"], timing, row["bytes"], row["tokens_inferred"]))
    pre, stop, show = sections["pre_write"], sections["stop"], sections["show"]
    out.append("pre_write holds: %d, resolved %d (%s); %d added context, %d silent" %
               (pre["holds"], pre["holds_resolved"], _shares_text(pre["outcome_shares"]), pre["context"], pre["silent"]))
    out.append("stop blocks: %d (%s), resolved %d (%s); %d repeated within %d s" %
               (stop["blocks"], ", ".join("%d %s" % (n, act) for act, n in stop["by_act"].items()),
                stop["blocks_resolved"], _shares_text(stop["outcome_shares"]),
                stop["repeats_within_60s"], REPEAT_SECONDS))
    out.append("show: %d injections in %d sessions (%s per session); record unchanged since the last injection: %d of %d" %
               (show["injections"], show["sessions"], show["per_session"], show["record_unchanged"],
                show["compared_with_previous"]))
    out.append("checks run: %d" % sections["check"]["runs"])
    out.append("Outcomes are proxies read from the next hook run, not verdicts. Unresolved events are left out of the shares.")
    if report["noise_signals"]:
        out.append("Noise signals (judge a few with: record.py label EVENT_ID useful|noise):")
        for signal in report["noise_signals"][:5]:
            out.append("- %d times, %s. Unlabelled: %s" %
                       (signal["events"], signal["signal"], ", ".join(signal["label"]) or "none"))
    agree = report["label_agreement"]
    if agree["labels"]:
        out.append("Labels: %d, of which %d have a proxy verdict and the proxy agrees with %d." %
                   (agree["labels"], agree["with_proxy"], agree["agree"]))
    else:
        out.append("Labels: none yet, so nothing shows how often the proxies are right.")
    return "\n".join(out)


def cmd_report(args, host):
    directory = log_dir()
    report = build_report(read_events(directory) if directory else [], args.days, time.time())
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(render(report, directory))
    return 0


def cmd_label(args, host):
    directory = log_dir()
    if not enabled() or not directory:
        print("LOG_OFF: the activity log is off (RUMBO_LOG=0 or no usable directory)", file=sys.stderr)
        return 2
    if args.event_id not in {row.get("id") for row in read_events(directory)}:
        print("UNKNOWN_EVENT: %s is not in the log; take an id from `record.py report`" % args.event_id,
              file=sys.stderr)
        return 2
    line = {"v": 1, "hook": "label", "of": args.event_id, "lab": args.verdict, "t": round(time.time(), 3)}
    try:
        _append(host, [line], line["t"])
    except OSError as error:
        print("LOG_UNWRITABLE: %s" % error, file=sys.stderr)
        return 2
    return 0
