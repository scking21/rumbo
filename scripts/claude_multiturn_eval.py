#!/usr/bin/env python3
"""Run Claude adapter eval cases as multi-turn conversations and summarize them.

Each blank-line-separated paragraph of a case's prompt.md (after its front
matter) is sent as its own turn with `claude -p --resume`, with the plugin
loaded from --plugin-dir, in a fresh project directory under --out. The
bundled cases are single prompts for `claude plugin eval`; sent one paragraph
at a time they exercise what only shows across turns: Stop gate blocks,
records that outlive the decisions behind them, and replies that name record
ids to the user. A paragraph that is exactly `[new session]` ends the
conversation: the next turn starts a fresh session in the same project, as a
person coming back another day would, and the run's transcript holds every
session in order.

This needs a logged-in Claude Code CLI and spends model usage on your account:
each session is a full conversation (a 15-turn sonnet session cost about
$0.6 to $1.1 when this was written), and sessions run at once share one usage
window, so a few in parallel can use it up. A turn that fails, for example on
a usage limit, ends its session, which is then reported as incomplete. With
--wait-on-limit HOURS, a turn that hits a usage limit waits instead, until the
reset the message names (or --limit-poll seconds when it names none), and is
sent again; when the prompt had already arrived, the session is asked to
continue. The agent under test runs shell commands without asking, so the
script refuses to run without --allow-shell; run it in a container or VM you
can discard. --no-plugin runs the sessions without the plugin, to compare.

    python3 scripts/claude_multiturn_eval.py --allow-shell --out /tmp/mt --runs 2 \\
        rumbo/evals/01-workshop-full rumbo/evals/02-launch-full

The summary counts the Stop hook's blocks, the writes the pre-write hook held
once, the replies that named a record id such as C5 to the user, and each
session's cost (`total_cost_usd` adds up over a resumed session, so a run's
cost is the last value of each of its sessions, added). Each session folder
gets progress.jsonl, a line per attempted turn, to follow a long run, and a
line naming each new conversation before its first call, so that --resume
finds a conversation even if the run was killed during that call. --grade
also runs the case's graders: an llm grader judges the file it focuses on
(plan.md), or for `focus: trace` the assistant's replies, or only those to the
turns in its `turns: [..]` front matter (counted without `[new session]`), with
a judge model and the majority of three votes; a file_exists grader globs its
path in the project. An incomplete session is not graded. Results are small
samples; compare arms over several runs.

--regrade DIR grades the complete sessions of an earlier run again with each
case's current graders, as a run with --grade would, without running any
session, and rewrites DIR/summary.json; use it after adding or changing a
grader. With --grader NAME (repeatable), only the graders named are graded
again and every other verdict is kept. Run it from the directory the run started in, since the summary keeps
case paths as given.

--resume, with the run's cases, --out, plugin and model, goes on with a run that
was interrupted before it wrote summary.json, for instance when the machine
restarted while a turn waited on a usage limit. Each conversation continues in
the session it had, from the first turn that got no result; a turn whose prompt
already reached the transcript is not sent again, the session is asked to
continue instead.

--rerun DIR runs the incomplete sessions of an earlier run again, in place and
with the run's plugin and model, for instance after a usage limit cut a batch
short; add --grade to grade them. Each one starts over in a fresh project, and
DIR/summary.json gets its new row.
"""
import argparse
import concurrent.futures
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

TOOLS = ["Bash", "Read", "Write", "Edit", "Skill", "Glob", "Grep"]
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
RECORD_ID = re.compile(r"\b[CI]\d+\b")
NEW_SESSION = "[new session]"
# What the runner sends when a turn it waited for had already reached the session.
CONTINUE = "Please continue from where you left off."
# "You've hit your 5-hour limit" has a hyphen in the word before "limit" (seen live).
LIMITED = re.compile(r"usage limit|limit reached|hit your (?:[\w-]+ )?limit|rate.?limit|overloaded|"
                     r"API Error:?\s*(?:429|529)", re.I)


def turns_of(case):
    with open(os.path.join(case, "prompt.md"), encoding="utf-8") as handle:
        text = handle.read()
    return [part.strip() for part in FRONT_MATTER.sub("", text).split("\n\n") if part.strip()]


def limit_wait(text, poll, moment=None):
    """Seconds to wait after a usage limit: until the reset the message names, plus two minutes, else poll.

    The CLI names the reset as a Unix time after "|", or as a clock time such as
    "resets 3pm" or "resets Mon 9:30am", in the zone it names in brackets or else
    this machine's.
    """
    moment = moment or datetime.datetime.now(datetime.timezone.utc)
    epoch = re.search(r"\|(\d{10})\b", text)
    if epoch:
        return max(60.0, int(epoch.group(1)) - moment.timestamp() + 120)
    clock = re.search(r"resets?\s+(?:at\s+|on\s+)?(?:(mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+)?"
                      r"(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\b", text, re.I)
    if not clock or int(clock.group(2)) > 12 or int(clock.group(3) or 0) > 59:
        return float(poll)
    zone = moment.astimezone().tzinfo
    named = re.search(r"\(([A-Za-z_]+(?:/[A-Za-z_]+)+|UTC)\)", text)
    if named:
        try:
            import zoneinfo
            zone = zoneinfo.ZoneInfo(named.group(1))
        except (ImportError, ValueError, KeyError, OSError):
            pass
    local = moment.astimezone(zone)
    hour = int(clock.group(2)) % 12 + (12 if clock.group(4).lower() == "p" else 0)
    target = local.replace(hour=hour, minute=int(clock.group(3) or 0), second=0, microsecond=0)
    if clock.group(1):
        day = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(clock.group(1).lower()[:3])
        target += datetime.timedelta(days=(day - target.weekday()) % 7)
    while target <= local:
        target += datetime.timedelta(days=7 if clock.group(1) else 1)
    return max(60.0, (target - local).total_seconds() + 120)


def _original_turns(transcript):
    """Exact original prompt sequence or None if the receipt is unreadable."""
    try:
        with open(transcript, encoding="utf-8") as handle:
            entries = [json.loads(line) for line in handle]
        return [text.strip() for entry in entries
                if (text := _typed(entry)) and text.strip() != CONTINUE]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def _resume_state(progress, transcript_of):
    """What an interrupted run already did: (its sessions in order, the turns that got a result,
    each session's last cost, the turns that got a result in each session), from its progress.jsonl.

    No file means nothing was sent: the runner notes each conversation before its first call.
    A file it cannot read whole raises ValueError, since what it lost may name a conversation
    that already has work in the project."""
    names, finished, costs, finished_in = [], set(), {}, {}
    try:
        with open(progress, encoding="utf-8") as handle:
            notes = [json.loads(line) for line in handle if line.strip()]
    except FileNotFoundError:
        return [], set(), {}, {}
    except (OSError, ValueError) as error:
        raise ValueError("cannot read %s, so cannot tell what was already sent: %s" % (progress, error))
    if not all(isinstance(note, dict) for note in notes):
        raise ValueError("cannot read %s, so cannot tell what was already sent" % progress)
    for note in notes:
        name = note.get("session")
        if name and name not in names:
            names.append(name)
        if not note.get("failure") and note.get("sent") in ("turn", "continue"):
            finished.add(note.get("turn"))
            finished_in.setdefault(name, set()).add(note.get("turn"))
        if name and isinstance(note.get("cost"), (int, float)):
            costs[names.index(name) + 1] = note["cost"]
    return names, finished, costs, finished_in


def _note(progress, note):
    """Append a note to progress.jsonl; the error if it could not be written, else None."""
    try:
        with open(progress, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(note) + "\n")
    except OSError as error:
        return error
    return None


def inherited_instructions(path):
    """Instruction files Claude Code would load into a session under path from the folders above it.

    It reads CLAUDE.md, CLAUDE.local.md and .claude/CLAUDE.md in every parent, so a run
    under the home folder loaded ~/.claude/CLAUDE.md, the owner's global instructions,
    as project instructions in every session (2026-12-11)."""
    found, folder = [], os.path.dirname(os.path.realpath(path))
    while True:
        for name in ("CLAUDE.md", "CLAUDE.local.md", os.path.join(".claude", "CLAUDE.md")):
            if os.path.isfile(os.path.join(folder, name)):
                found.append(os.path.join(folder, name))
        parent = os.path.dirname(folder)
        if parent == folder:
            return found
        folder = parent


def isolated_env(out, **extra):
    """The environment for a claude call: its own config directory under out.

    Through 0.3.52 test sessions ran in the owner's own config, so every session,
    --no-plugin included, loaded their global instructions, their hooks and their
    installed copy of the plugin. Sign-in still comes from the environment
    (CLAUDE_CODE_OAUTH_TOKEN, as claude-headless sets it)."""
    config = os.path.join(os.path.realpath(out), "config")
    os.makedirs(config, exist_ok=True)
    return dict(os.environ, CLAUDE_CONFIG_DIR=config, **extra)


def run_session(case, plugin, model, out, timeout=900, wait_hours=0.0, poll=900, resume=False):
    project = os.path.join(out, "project")
    os.makedirs(project, exist_ok=True)
    env = isolated_env(out, RUMBO_STATE_DIR=os.path.join(out, "state"))
    slug = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(project))

    def transcript_of(name):
        return os.path.join(env["CLAUDE_CONFIG_DIR"], "projects", slug, name + ".jsonl")

    # One session per conversation: [new session] starts the next one.
    session, sessions, costs, failure, number, done_turns = None, [None], {}, None, 0, 0
    progress = os.path.join(out, "progress.jsonl")
    delivered, expected = [], []
    # Resuming: each conversation goes on in the session it had, from the first turn
    # without a result. A turn whose prompt reached the transcript is not sent again.
    try:
        earlier, finished, earlier_costs, finished_in = (_resume_state(progress, transcript_of) if resume
                                                         else ([], set(), {}, {}))
    except ValueError as error:
        return {"session": None, "sessions": [], "turns": 0, "cost": None,
                "failure": "not resuming: %s" % error, "transcript": None}
    costs.update(earlier_costs)
    received = []

    def enter(index):
        """Go on in the conversation this one had, or None when its receipts cannot be trusted."""
        nonlocal session, received
        received = []
        if index < len(earlier):
            session = sessions[-1] = earlier[index]
            got = _original_turns(transcript_of(session))
            # A transcript that is unreadable, or holds fewer prompts than turns that got a
            # result in it, was lost or damaged, not unstarted: sending them again would
            # replay work on a project that already has it.
            if got is None or len(got) < len(finished_in.get(session, ())):
                return "cannot verify the prompts already delivered to session %s; not resuming it" % session
            received = got
        return None

    failure = enter(0)
    for turn in turns_of(case):
        if failure:
            break
        if turn == NEW_SESSION:
            if sessions[-1] is not None:
                sessions.append(None)
            session, delivered = None, []
            failure = enter(len(sessions) - 1)
            continue
        number += 1
        expected.append(turn)
        text, waited, attempt = turn, 0.0, 0
        if len(delivered) < len(received) and received[len(delivered)] == turn:
            if number in finished or len(delivered) + 1 < len(received):
                delivered.append(turn)
                done_turns += 1
                continue
            text = CONTINUE
        while True:
            attempt += 1
            if not session:
                # The runner names a new conversation and notes the name before the first
                # call, so a run killed during that call can still find it on --resume.
                session = sessions[-1] = str(uuid.uuid4())
                error = _note(progress, {"turn": number, "attempt": attempt, "sent": "start", "session": session})
                if error:
                    # Unnoted, the conversation could not be found on --resume, which would
                    # send its prompt again in a new session: send nothing (review of 0.3.52).
                    session = sessions[-1] = None
                    failure = "turn %d: could not note the new session in %s: %s" % (number, progress, error)
                    break
            command = ["claude", "-p", text, "--model", model]
            if plugin:
                command += ["--plugin-dir", plugin]
            command += ["--output-format", "json", "--allowedTools", *TOOLS,
                        "--disallowedTools", "WebFetch", "WebSearch", "Agent", "Task"]
            # A named conversation with no transcript yet never started: start it under its name.
            command += ["--resume" if os.path.isfile(transcript_of(session)) else "--session-id", session]
            failure, result, started = None, {}, time.time()
            try:
                done = subprocess.run(command, cwd=project, env=env, capture_output=True, text=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                failure = "turn %d: no result within %d s" % (number, timeout)
            except OSError as error:
                failure = "turn %d: could not run claude: %s" % (number, error)
            else:
                try:
                    result = json.loads(done.stdout)
                except ValueError:
                    failure = "turn %d: claude -p printed no result: %s" % (number, (done.stderr or done.stdout)[-300:])
                if not isinstance(result, dict):
                    failure, result = failure or "turn %d: claude -p printed no result" % number, {}
                if result.get("session_id"):
                    session = sessions[-1] = result["session_id"]
                if result.get("is_error"):
                    failure = "turn %d: %s" % (number, str(result.get("result"))[:200])
            pause = None
            if failure and wait_hours and LIMITED.search(failure) and waited < wait_hours * 3600:
                pause = min(limit_wait(failure, poll), wait_hours * 3600 - waited)
            note = {"turn": number, "attempt": attempt, "sent": "turn" if text == turn else "continue",
                    "session": session, "seconds": round(time.time() - started, 1),
                    "cost": result.get("total_cost_usd"), "failure": failure, "wait": pause and round(pause)}
            _note(progress, note)
            if pause is None:
                break
            # Check the exact original prompt at this ordinal in this session.
            # A previous continuation or identical earlier prompt proves nothing.
            observed = _original_turns(transcript_of(session))
            if observed == delivered + [turn]:
                text = CONTINUE
            elif observed == delivered:
                text = turn
            else:
                failure = "turn %d: could not verify prompt delivery before retry" % number
                break
            time.sleep(pause)
            waited += pause
        if failure:
            break
        delivered.append(turn)
        done_turns += 1
        costs[len(sessions)] = result.get("total_cost_usd")
    copy = None
    parts = [transcript_of(name) for name in sessions if name and os.path.isfile(transcript_of(name))]
    if parts:
        copy = os.path.join(out, "transcript.jsonl")
        with open(copy, "w", encoding="utf-8") as target:
            for part in parts:
                with open(part, encoding="utf-8") as source:
                    shutil.copyfileobj(source, target)
    if not failure and expected:
        observed = _original_turns(copy) if copy else []
        if observed != expected:
            failure = "transcript does not verify all %d original prompts in order" % len(expected)
    # total_cost_usd adds up over a resumed session: each conversation's last value, added.
    spent = [cost for cost in costs.values() if isinstance(cost, (int, float))]
    return {"session": session, "sessions": [name for name in sessions if name], "turns": done_turns,
            "cost": round(sum(spent), 6) if spent else None, "failure": failure, "transcript": copy}


def _typed(entry):
    """The text of a message typed into the session, by the person or the runner, else None.

    None for a tool result, skill text, hook feedback or a compaction summary.
    """
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary") or "toolUseResult" in entry:
        return None
    content = entry.get("message", {}).get("content")
    text = content if isinstance(content, str) else " ".join(
        block.get("text", "") for block in content or [] if isinstance(block, dict) and block.get("type") == "text")
    # A background shell task's completion notice arrives as a user entry too.
    if not text or text.startswith(("Base directory", "Stop hook feedback", "<task-notification>")):
        return None
    return text


def _is_user_turn(entry):
    """True for a case turn the person typed: not a tool result, skill text, hook feedback,
    a compaction summary or the runner's request to continue after a usage limit."""
    text = _typed(entry)
    return bool(text) and text.strip() != CONTINUE


def replies(transcript, turns=None):
    """What the assistant wrote to the person: every text message, marked with its turn.

    With turns, only the messages in those turns (numbered from 1, without [new session]).
    """
    turn, parts = 0, []
    with open(transcript, encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            turn += _is_user_turn(entry)
            if entry.get("type") == "assistant" and (turns is None or turn in turns):
                for block in entry.get("message", {}).get("content") or []:
                    if block.get("type") == "text" and block.get("text", "").strip():
                        parts.append("[reply in turn %d]\n%s" % (turn, block["text"].strip()))
    return "\n\n".join(parts)


def read_session(transcript):
    """(blocks, turns whose replies name a record id, holds): blocks and holds are (turn, reason).

    A hold is a write the plugin's pre-write hook denied once so the agent reads
    its lines first: the tool result is an error that starts "PreToolUse:".
    """
    turn, blocks, naming, holds = 0, [], set(), []
    with open(transcript, encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            attachment = entry.get("attachment") if isinstance(entry.get("attachment"), dict) else {}
            turn += _is_user_turn(entry)
            if attachment.get("hookEvent") == "Stop" and attachment.get("type") == "hook_blocking_error":
                blocks.append((turn, attachment.get("blockingError", {}).get("blockingError", "")))
            content = entry.get("message", {}).get("content") if entry.get("type") == "user" else None
            for block in content if isinstance(content, list) else []:
                text = block.get("content") if isinstance(block, dict) and block.get("type") == "tool_result" else None
                if isinstance(text, list):
                    text = " ".join(part.get("text", "") for part in text if isinstance(part, dict))
                if block.get("is_error") and isinstance(text, str) and text.startswith("PreToolUse:") and "rumbo:" in text:
                    holds.append((turn, text.split(": ", 1)[-1] if ": " in text else text))
            if entry.get("type") == "assistant":
                for block in entry.get("message", {}).get("content") or []:
                    if block.get("type") == "text" and RECORD_ID.search(block.get("text", "")):
                        naming.add(turn)
    return blocks, sorted(naming), holds


def _judge_vote(prompt, judge):
    """Evaluate the supplied text without loading the tested project's files or settings."""
    try:
        with tempfile.TemporaryDirectory(prefix="rumbo-eval-judge-") as directory:
            if inherited_instructions(os.path.join(directory, "x")):
                return "ERROR"
            config = os.path.join(directory, "config")
            os.mkdir(config)
            # Retain process and documented authentication essentials only. In
            # particular, do not forward instruction or plugin override variables.
            allowed = {"PATH", "HOME", "USERPROFILE", "USER", "LOGNAME", "LANG",
                       "TMPDIR", "TEMP", "TMP", "SystemRoot", "COMSPEC", "PATHEXT",
                       "SSL_CERT_FILE", "SSL_CERT_DIR", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"}
            env = {k: v for k, v in os.environ.items() if k in allowed or k.startswith("LC_")}
            env["CLAUDE_CONFIG_DIR"] = config
            done = subprocess.run(["claude", "-p", "--model", judge, "--tools", "",
                                   "--output-format", "json"], input=prompt, capture_output=True,
                                  text=True, timeout=300, cwd=directory, env=env)
            answer = json.loads(done.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return "ERROR"
    if done.returncode or not isinstance(answer, dict) or answer.get("is_error"):
        return "ERROR"
    result = answer.get("result")
    if not isinstance(result, str) or not result.strip():
        return "ERROR"
    lines = result.strip().splitlines()
    standalone = re.compile(r"(?:VERDICT:\s*)?\**\s*(PASS|FAIL)\s*\**[.!]?", re.I)
    terminal = standalone.fullmatch(lines[-1].strip())
    opinions = VERDICT_LINE.findall(result)
    opinions.extend(found[1] for line in lines
                    for found in [standalone.fullmatch(line.strip())] if found)
    if not terminal or any(vote.upper() != terminal[1].upper() for vote in opinions):
        return "ERROR"
    return terminal[1].upper()


def grade(case, project, transcript, judge, only=None):
    """Verdict per grader: PASS, FAIL, ERROR (no judge answer), MISSING (no evidence) or SKIPPED (unsupported).

    An llm grader whose focus is a file judges that file; any other llm grader
    (focus: trace) judges the assistant's replies, and with context: person it is
    also shown the person's numbered messages (up to its last turn), so it can tell
    what the person answered or asked for. A file_exists grader globs
    its path in the project. An LLM file grader with required: true fails on a
    missing or blank file. With only, just the graders it names are graded,
    and their votes join the ones saved earlier.
    """
    verdicts, all_votes = {}, {}
    folder = os.path.join(case, "graders")
    for name in sorted(os.listdir(folder)):
        key = name[:-3]
        if only is not None and key not in only:
            continue
        with open(os.path.join(folder, name), encoding="utf-8") as handle:
            text = handle.read()
        meta = FRONT_MATTER.match(text)
        header = meta.group(1) if meta else ""
        kind = (re.search(r"^type:\s*(\S+)", header, re.M) or [None, None])[1]
        if kind == "file_exists":
            pattern = re.search(r'^path:\s*"?([^"\n]+?)"?\s*$', header, re.M)
            wanted = re.search(r"^exists:\s*(true|false)\s*$", header, re.M | re.I)
            if not pattern or not wanted:
                verdicts[key] = "SKIPPED"
                continue
            found = bool(glob.glob(os.path.join(project, pattern.group(1)), recursive=True))
            verdicts[key] = "PASS" if found == (wanted.group(1).lower() == "true") else "FAIL"
            continue
        if kind != "llm":
            verdicts[key] = "SKIPPED"
            continue
        focus = re.search(r"^focus:\s*\{[^}]*source:\s*file[^}]*path:\s*([^\s},]+)", header, re.M)
        required = focus and re.search(r"^required:\s*true\s*$", header, re.M | re.I)
        if focus:
            target = os.path.join(project, focus.group(1))
            root, resolved = os.path.realpath(project), os.path.realpath(target)
            if os.path.commonpath((root, resolved)) != root or not os.path.isfile(target):
                document = ""
            else:
                try:
                    with open(resolved, encoding="utf-8") as handle:
                        document = handle.read()
                except (OSError, UnicodeError):
                    verdicts[key] = "FAIL" if required else "ERROR"
                    continue
        else:
            wanted = re.search(r"^turns:\s*\[([^\]]*)\]", header, re.M)
            turns = {int(number) for number in re.findall(r"\d+", wanted.group(1))} if wanted else None
            document = replies(transcript, turns) if transcript else ""
        if not document.strip():
            verdicts[key] = "FAIL" if required else "MISSING"
            continue
        person = ""
        if not focus and re.search(r"^context:\s*person\s*$", header, re.M):
            said = [turn for turn in turns_of(case) if turn != NEW_SESSION]
            last = max(turns) if turns else len(said)
            person = "<person_messages>\n%s\n</person_messages>\n\n" % "\n\n".join(
                "[person in turn %d]\n%s" % (number, words) for number, words in enumerate(said, 1) if number <= last)
        prompt = "%s\n\n%s<document>\n%s\n</document>\n\n%s" % (FRONT_MATTER.sub("", text).strip(), person,
                                                                document, VERDICT_ASK)
        # The prompt goes on stdin; large transcripts may exceed argument limits.
        votes = [_judge_vote(prompt, judge) for _ in range(3)]
        verdicts[name[:-3]] = verdict_of(votes)
        all_votes[name[:-3]] = votes
    # Each judge's votes, beside the session, to see how often the judges disagree.
    votes_path = os.path.join(os.path.dirname(os.path.normpath(project)), "judge-votes.json")
    if only is not None:
        try:
            with open(votes_path, encoding="utf-8") as handle:
                earlier = json.load(handle)
            if isinstance(earlier, dict):
                all_votes = dict(earlier, **all_votes)
        except (OSError, ValueError):
            pass
    try:
        with open(votes_path, "w", encoding="utf-8") as handle:
            json.dump(all_votes, handle, indent=1)
    except OSError:
        pass
    return verdicts


# Asked for a bare word, a small judge split its three votes on about a third of
# the gradings of one 24-session run, including replies that plainly met the
# grader. Reasoning first and a verdict line last makes each vote a judgment.
VERDICT_ASK = ("Think it through in two or three sentences, quoting the reply where it matters, then end with a "
               "line that is exactly VERDICT: PASS or VERDICT: FAIL.")
VERDICT_LINE = re.compile(r"VERDICT:\s*\**\s*(PASS|FAIL)\b", re.IGNORECASE)


def vote_of(result):
    """PASS or FAIL from the judge's last verdict line, a bare PASS or FAIL, or ERROR without either."""
    text = str(result or "").strip()
    found = VERDICT_LINE.findall(text)
    if found:
        return found[-1].upper()
    word = (text.split() or ["?"])[0].strip("*.:").upper()
    return word if word in ("PASS", "FAIL") else "ERROR"


def verdict_of(votes):
    """The majority of the votes that gave a verdict; ERROR without a majority of at least two."""
    passed, failed = votes.count("PASS"), votes.count("FAIL")
    if passed >= 2 and passed > failed:
        return "PASS"
    if failed >= 2 and failed > passed:
        return "FAIL"
    return "ERROR"


def regrade(folder, judge, errors_only=False, graders=None):
    """Grade an earlier run's complete sessions again with each case's current graders.

    With errors_only, only the graders whose verdict is ERROR are graded again
    (a usage limit, say, cut the judge off) and every other verdict is kept.
    With graders, a set of grader names, only those are graded again (one was
    changed, say) and every other verdict is kept.
    """
    path = os.path.join(folder, "summary.json")
    with open(path, encoding="utf-8") as handle:
        summary = json.load(handle)

    def saved_project(row):
        name = "%s-%d" % (os.path.basename(os.path.normpath(row["case"])), row["run"])
        return os.path.join(folder, name, "project")

    # Validate every eligible session before any judging or summary mutation.
    for row in summary["sessions"]:
        if not row.get("failure"):
            inside_saved_project = os.path.join(saved_project(row), "x")
            if inherited_instructions(inside_saved_project):
                print("regrade stopped: inherited instructions in a saved session", file=sys.stderr)
                return 2
    for row in summary["sessions"]:
        # An incomplete session is never regraded.
        if row.get("failure"):
            continue
        if not os.path.isdir(os.path.join(row["case"], "graders")):
            print("%s run %d: no graders at %s; run --regrade from where the run started" % (
                os.path.basename(os.path.normpath(row["case"])), row["run"], row["case"]), file=sys.stderr)
            continue
        # Older summaries can claim completion even if a retry silently dropped a prompt.
        # Keep the legacy no-transcript behavior only for cases that do not require receipts.
        with open(os.path.join(row["case"], "prompt.md"), encoding="utf-8") as handle:
            meta = FRONT_MATTER.match(handle.read())
        strict = meta and re.search(r"^require_prompt_receipts:\s*true\s*$", meta.group(1), re.M | re.I)
        transcript = row.get("transcript")
        if transcript or strict:
            expected = [turn for turn in turns_of(row["case"]) if turn != NEW_SESSION]
            if not transcript or _original_turns(transcript) != expected:
                row["failure"] = "transcript does not verify all %d original prompts in order" % len(expected)
                row.pop("graders", None)
                continue
        project = saved_project(row)
        if not errors_only and graders is None:
            row["graders"] = grade(row["case"], project, row.get("transcript"), judge)
            continue
        earlier = row.get("graders") or {}
        only = {name for name, verdict in earlier.items() if verdict == "ERROR"} if errors_only else set()
        if graders is not None:
            only |= graders
        if only:
            row["graders"] = dict(earlier, **grade(row["case"], project,
                                                   row.get("transcript"), judge, only))
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=1)
    report(summary["sessions"])
    return 0


def report(rows):
    for row in rows:
        graded = row.get("graders")
        grade_summary = ""
        if graded is not None:
            verdicts = list(graded.values())
            scored = verdicts.count("PASS") + verdicts.count("FAIL")
            grade_summary = ", graders %d/%d" % (verdicts.count("PASS"), scored)
            if scored < len(verdicts):
                grade_summary += ", %d unscored" % (len(verdicts) - scored)
        print("%s run %d: %d turns, $%.3f, %d Stop blocks at turns %s, %d write holds at turns %s, "
              "record ids named at turns %s%s%s" % (
            os.path.basename(os.path.normpath(row["case"])), row["run"], row["turns"], row["cost"] or 0,
            len(row["blocks"]), [b["turn"] for b in row["blocks"]],
            len(row.get("holds") or []), [h["turn"] for h in row.get("holds") or []], row["naming_ids"],
            grade_summary,
            "" if not row["failure"] else ", INCOMPLETE (%s)" % row["failure"]))


def run_one(case, n, root, plugin, model, turn_timeout, judge=None, wait_hours=0.0, poll=900, resume=False):
    """Run of case number n under root, as a summary row; with judge, a complete session is graded."""
    out = os.path.join(root, "%s-%d" % (os.path.basename(os.path.normpath(case)), n))
    row = dict(case=case, run=n, session=None, turns=0, cost=None, transcript=None, failure=None,
               blocks=[], naming_ids=[], holds=[])
    # One broken session, transcript or judge must not lose the others' results.
    try:
        row.update(run_session(case, plugin, model, out, turn_timeout, wait_hours, poll, resume))
        if row["transcript"]:
            blocks, row["naming_ids"], holds = read_session(row["transcript"])
            row["blocks"] = [{"turn": turn, "reason": reason} for turn, reason in blocks]
            row["holds"] = [{"turn": turn, "reason": reason} for turn, reason in holds]
        # An incomplete session has no final artifact to judge, and judging a
        # partial one would mix unfinished cases into the comparison.
        if judge and not row["failure"]:
            row["graders"] = grade(case, os.path.join(out, "project"), row["transcript"], judge)
    except Exception as error:
        row["failure"] = row["failure"] or "%s: %s" % (type(error).__name__, error)
    if row["failure"]:
        row["failure"] = " ".join(row["failure"].split())
    return row


def rerun(folder, judge, jobs, turn_timeout, wait_hours=0.0, poll=900):
    """Run an earlier run's incomplete sessions again, in place, with the run's plugin and model."""
    path = os.path.join(folder, "summary.json")
    with open(path, encoding="utf-8") as handle:
        summary = json.load(handle)
    rows = summary["sessions"]
    todo = []
    for index, row in enumerate(rows):
        if not row.get("failure"):
            continue
        if not os.path.isfile(os.path.join(row["case"], "prompt.md")):
            print("%s run %d: no case at %s; run --rerun from where the run started" % (
                os.path.basename(os.path.normpath(row["case"])), row["run"], row["case"]), file=sys.stderr)
            continue
        todo.append(index)

    def again(index):
        row = rows[index]
        out = os.path.join(folder, "%s-%d" % (os.path.basename(os.path.normpath(row["case"])), row["run"]))
        # The session starts over in a fresh project, as in the first run.
        if os.path.realpath(os.path.dirname(out)) == os.path.realpath(folder) and os.path.isdir(out):
            shutil.rmtree(out)
        return run_one(row["case"], row["run"], folder, summary["plugin"], summary["model"], turn_timeout, judge,
                       wait_hours, poll)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for index, row in zip(todo, pool.map(again, todo)):
            rows[index] = row
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=1)
    report(rows)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("cases", nargs="*", help="eval case directories holding prompt.md")
    parser.add_argument("--out", help="new or empty directory for sessions and summary.json")
    parser.add_argument("--regrade", metavar="DIR",
                        help="grade an earlier run's sessions in DIR again instead of running sessions")
    parser.add_argument("--errors-only", action="store_true",
                        help="with --regrade, grade again only the verdicts the judge could not give")
    parser.add_argument("--grader", action="append", metavar="NAME",
                        help="with --regrade, grade again only this grader (repeatable); keep the other verdicts")
    parser.add_argument("--rerun", metavar="DIR",
                        help="run an earlier run's incomplete sessions in DIR again, with its plugin and model")
    parser.add_argument("--plugin-dir", default=os.path.join(os.path.dirname(__file__), os.pardir, "rumbo"))
    parser.add_argument("--no-plugin", action="store_true", help="run the sessions without the plugin, to compare")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=1, help="sessions to run at once; they share one usage window")
    parser.add_argument("--turn-timeout", type=int, default=900, help="seconds a turn may take")
    parser.add_argument("--wait-on-limit", type=float, default=0.0, metavar="HOURS",
                        help="wait up to HOURS in all for a turn's usage limit to reset, then send it again")
    parser.add_argument("--limit-poll", type=int, default=900, metavar="SECONDS",
                        help="with --wait-on-limit, seconds between tries when the limit names no reset")
    parser.add_argument("--resume", action="store_true",
                        help="go on with an interrupted run in --out, with the same cases, plugin and model: each "
                             "conversation picks up in its own session at the first turn without a result")
    parser.add_argument("--grade", action="store_true")
    parser.add_argument("--judge-model", default="haiku")
    parser.add_argument("--allow-shell", action="store_true",
                        help="required: the agent under test runs shell commands without asking")
    args = parser.parse_args(argv)
    if args.regrade:
        if args.cases or args.out:
            parser.error("--regrade takes the run's directory only, no cases or --out")
        inherited = inherited_instructions(os.path.join(args.regrade, "x"))
        if inherited:
            parser.error("regrading sessions under %s could use contaminated evidence; inherited instructions: %s"
                         % (args.regrade, ", ".join(inherited)))
        if shutil.which("claude") is None:
            parser.error("the claude CLI is not on PATH")
        return regrade(args.regrade, args.judge_model, args.errors_only,
                       set(args.grader) if args.grader else None)
    if args.errors_only:
        parser.error("--errors-only goes with --regrade DIR")
    if args.grader:
        parser.error("--grader goes with --regrade DIR")
    if args.rerun:
        if args.cases or args.out:
            parser.error("--rerun takes the run's directory only, no cases or --out")
    elif not args.cases or not args.out:
        parser.error("give the case directories and --out, --regrade DIR or --rerun DIR")
    if not args.allow_shell:
        parser.error("--allow-shell is required; the agent under test runs shell commands without asking")
    if shutil.which("claude") is None:
        parser.error("the claude CLI is not on PATH")
    inherited = inherited_instructions(os.path.join(args.rerun or args.out, "x"))
    if inherited:
        parser.error("sessions under %s would load %s; put the run outside those folders, under /tmp for one"
                     % (args.rerun or args.out, ", ".join(inherited)))
    if args.rerun:
        return rerun(args.rerun, args.judge_model if args.grade else None, args.jobs, args.turn_timeout,
                     args.wait_on_limit, args.limit_poll)
    if os.path.isdir(args.out) and os.listdir(args.out) and not args.resume:
        parser.error("--out must be a new or empty directory")
    plugin = None if args.no_plugin else os.path.realpath(args.plugin_dir)
    jobs = [(case, n) for case in args.cases for n in range(1, args.runs + 1)]

    def one(job):
        return run_one(job[0], job[1], args.out, plugin, args.model, args.turn_timeout,
                       args.judge_model if args.grade else None, args.wait_on_limit, args.limit_poll, args.resume)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        rows = list(pool.map(one, jobs))
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"plugin": plugin, "model": args.model, "sessions": rows}, handle, indent=1)
    report(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
