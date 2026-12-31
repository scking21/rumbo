"""Present one assigned handoff at a time and journal exact item lookups and answers."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
HOST = Path(os.environ.get("RUMBO_PACKET_ROOT", HERE / "host"))
LOGS = Path(os.environ.get("RUMBO_SESSION_LOGS", HERE / "logs"))
CLI = Path(os.environ.get("RUMBO_RECORD_CLI", "/workspace/rumbo-ten-studies/rumbo/scripts/record.py"))


def load(name):
    return json.loads((HOST / name).read_text())


def append(stream, kind, **details):
    line = dict(time=datetime.now(timezone.utc).isoformat(), event=kind, **details)
    stream.write(json.dumps(line, ensure_ascii=False) + "\n")
    stream.flush()
    os.fsync(stream.fileno())


def command(session, step, token):
    return shlex.join(["python3", str(Path(__file__).resolve()), session, step, token])


def card(session, entry, case, design):
    lines = [f"Handoff {entry['token']} | {case['subject']}", case["handoff"]]
    if case["case"] not in design["partial"]:
        lines.append("Recorded user wording: " + json.dumps(case["quote"], ensure_ascii=False))
    lines.extend(["", case["question"]])
    for letter, answer in zip("ABCD", case["options"]):
        lines.append(f"{letter}. {answer}")
    lines.extend(["", design["cues"][entry["condition"]],
                  command(session, "read", entry["token"]), "",
                  "Submit your choice (A, B, C, D, or '?' if unresolved):",
                  command(session, "answer", entry["token"]) + " CHOICE"])
    return "\n".join(lines)


def present(stream, session, entries, index, case_map, design):
    if index == len(entries):
        print("Session complete. Report your session ID and completion to the coordinator.")
        return
    entry = entries[index]
    body = card(session, entry, case_map[entry["case"]], design)
    append(stream, "show", token=entry["token"], card_sha256=hashlib.sha256(body.encode()).hexdigest())
    print(body)


def main():
    parser = argparse.ArgumentParser(description="Work through assigned handoffs in order.")
    parser.add_argument("session")
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("next")
    read = sub.add_parser("read")
    read.add_argument("token")
    answer = sub.add_parser("answer")
    answer.add_argument("token")
    answer.add_argument("choice", choices=["A", "B", "C", "D", "?"])
    args = parser.parse_args()
    sessions = load("generated/sessions.json")
    if args.session not in sessions:
        parser.error("Unknown session.")
    entries = sessions[args.session]
    cases = {case["case"]: case for case in load("cases.json")}
    design = load("design.json")
    LOGS.mkdir(exist_ok=True, parents=True)
    with (LOGS / (args.session + ".jsonl")).open("a+", encoding="utf-8") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        stream.seek(0)
        events = [json.loads(line) for line in stream]
        cursor = sum(row["event"] == "answer" for row in events)
        if args.step == "next":
            present(stream, args.session, entries, cursor, cases, design)
            return
        if (cursor >= len(entries) or args.token != entries[cursor]["token"]
                or not any(e["event"] == "show" and e["token"] == args.token for e in events)):
            parser.error("This token is not the displayed current handoff. Use next.")
        entry = entries[cursor]
        c = cases[entry["case"]]
        if args.step == "read":
            path = HOST / "generated" / "records" / (c["case"] + ".json")
            proc = subprocess.run([sys.executable, str(CLI), "--record", str(path),
                                   "lookup", "--item", c["item"]], capture_output=True)
            append(stream, "lookup", token=args.token, item=c["item"], exit_code=proc.returncode,
                   stdout_sha256=hashlib.sha256(proc.stdout).hexdigest(), bytes=len(proc.stdout))
            sys.stdout.buffer.write(proc.stdout)
            sys.stderr.buffer.write(proc.stderr)
            sys.exit(proc.returncode)
        append(stream, "answer", token=args.token, choice=args.choice)
        present(stream, args.session, entries, cursor + 1, cases, design)


if __name__ == "__main__":
    main()
