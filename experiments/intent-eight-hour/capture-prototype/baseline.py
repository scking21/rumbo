"""Replay real Rumbo hooks and the built Codex helper using synthetic inputs only."""

import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "source-contract"
FIXTURES = PRIOR / "evidence/archives/anthropic-uuid"
TOOLS = runpy.run_path(str(PRIOR / "entrypoints.py"))
EVIDENCE = HERE / "evidence/baseline.json"
PIN = TOOLS["PIN"]
# Synthetic values in the SDK's optional hook field, deliberately independent
# of every transcript row UUID. No equality contract is assumed in the probe.
PROMPTS = [
    "40000000-0000-4000-8000-000000000001",
    "40000000-0000-4000-8000-000000000002",
    "40000000-0000-4000-8000-000000000003",
]


def normal_calls(work, plugin, wrapper, isolated_env, label):
    project = work / label
    project.mkdir()
    (project / ".gitignore").write_text(".rumbo/\n")
    record = project / ".rumbo/record.json"
    transcript = project / "supplied.jsonl"
    ledger_file = record.with_name("verified-quotes.json")
    state = project / "hook-state"
    env = dict(isolated_env, CLAUDE_PLUGIN_ROOT=str(plugin), CLAUDE_PROJECT_DIR=str(project),
               RUMBO_STATE_DIR=str(state))
    config = json.loads((plugin / "hooks/hooks.json").read_text())["hooks"]
    hooks = {event: config[event][0]["hooks"][0]["command"] for event in ("UserPromptSubmit", "Stop")}

    def cli(*args, stdin=""):
        return TOOLS["run"]([*TOOLS["PYTHON"], wrapper, args[0], "--record", record, *args[1:]],
                            project, env, stdin)

    def invoke(event, session, prompt_id, extra):
        payload = dict(hook_event_name=event, session_id=session, prompt_id=prompt_id, cwd=str(project),
                       transcript_path=str(transcript), **extra)
        return TOOLS["run"](["/bin/sh", "-c", hooks[event]], project, env, json.dumps(payload))

    def markers():
        return {p.name: p.read_text() for p in sorted(state.glob("*")) if p.is_file()}

    raw = (FIXTURES / "original.jsonl").read_bytes().splitlines(keepends=True)
    rows = [json.loads(line) for line in raw]
    quote = rows[1]["message"]["content"]
    assert quote == rows[3]["message"]["content"]
    assert not set(PROMPTS) & {row["uuid"] for row in rows}
    init = cli("init", "--objective", "Plan the return dates", "--quote", "-",
               stdin=rows[0]["message"]["content"] + "\n")
    shows = []
    for index, (line, prompt_id) in enumerate(zip((2, 4), PROMPTS), start=1):
        # Construct a favorable complete-through-this-prompt snapshot. Actual
        # callback/file ordering is outside the shipped interface established here.
        transcript.write_bytes(b"".join(raw[:line]))
        output = invoke("UserPromptSubmit", rows[0]["sessionId"], prompt_id, {"prompt": quote})
        shows.append({"submission": index, "snapshot_lines": line, "transcript_sha256": TOOLS["sha"](transcript.read_bytes()),
                      "session_id": rows[0]["sessionId"], "prompt_id": prompt_id,
                      "output": output, "record_sha256": TOOLS["sha"](record.read_bytes()),
                      "ledger": TOOLS["masked_ledger"](ledger_file), "markers": markers()})
    # Both counterfactuals create the same item after both submissions. A record
    # can cite an earlier message; the evaluator keeps which one apart from CLI inputs.
    saved = json.loads(record.read_text())
    saved["items"] = [{"id": "Day", "status": "preference", "text": "The chosen day",
                       "scope": "these returns", "quote": quote, "replaces": []}]
    record.write_text(json.dumps(saved, indent=2) + "\n")
    record_bytes = record.read_bytes()
    transcript.write_bytes(b"".join(raw))
    stop = invoke("Stop", rows[0]["sessionId"], PROMPTS[1], {"stop_hook_active": False})
    first_ledger = TOOLS["masked_ledger"](ledger_file)
    first_markers = markers()
    checked = cli("check")
    lookup = cli("lookup", "--item", "Day")
    foreign = (FIXTURES / "foreign-archive.jsonl").read_bytes()
    foreign_rows = [json.loads(line) for line in foreign.splitlines()]
    assert {r["sessionId"] for r in foreign_rows}.isdisjoint({r["sessionId"] for r in rows})
    assert not set(PROMPTS) & {r["uuid"] for r in foreign_rows}
    transcript.write_bytes(foreign)
    foreign_sid = foreign_rows[0]["sessionId"]
    foreign_show = invoke("UserPromptSubmit", foreign_sid, PROMPTS[2], {"prompt": quote})
    foreign_stop = invoke("Stop", foreign_sid, PROMPTS[2], {"stop_hook_active": False})
    assert record.read_bytes() == record_bytes
    return {
        "commands": hooks, "codex_init": init, "prompt_observations": shows,
        "record": saved, "record_sha256": TOOLS["sha"](record_bytes), "stop": stop,
        "first_session_ledger": first_ledger, "first_session_markers": first_markers,
        "codex_check": checked, "codex_lookup": lookup,
        "foreign_archive": {"sha256": TOOLS["sha"](foreign), "session_id": foreign_sid,
                            "prompt_id": PROMPTS[2], "show": foreign_show, "stop": foreign_stop,
                            "ledger": TOOLS["masked_ledger"](ledger_file), "markers": markers()},
    }


def collect(work):
    source = work / "pinned"
    TOOLS["export_source"](source)
    show = source / "rumbo/scripts/show.sh"
    show.write_bytes(subprocess.check_output(["git", "show", PIN + ":rumbo/scripts/show.sh"],
                                             cwd=TOOLS["REPO"]))
    show.chmod(0o755)
    home = work / "fixture-home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C",
           "COLUMNS": "80", "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    wrapper, build = TOOLS["package"](source, work, env)
    first = normal_calls(work, source / "rumbo", wrapper, env, "first")
    second = normal_calls(work, source / "rumbo", wrapper, env, "second")
    assert first == second
    fingerprint = TOOLS["sha"](json.dumps(first, sort_keys=True).encode())
    return {
        "pin": PIN, "fixture_folder": "../source-contract/evidence/archives/anthropic-uuid/",
        "runtime_sha256": build["runtime_sha256"], "package_version": build["local_manifest_version"],
        "replication": [
            {"evaluator_truth_line": line, "evaluator_hook_prompt_id": PROMPTS[i], "observed_sha256": fingerprint}
            for i, line in enumerate((2, 4))
        ],
        "identical_observations": first,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "replay"))
    parser.add_argument("--scratch", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="capture-baseline-", dir=args.scratch) as temp:
        result = collect(Path(temp))
    data = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    if args.mode == "capture":
        EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
        with EVIDENCE.open("xb") as handle:
            handle.write(data)
    elif EVIDENCE.read_bytes() != data:
        raise SystemExit("Baseline replay differs")
    print(TOOLS["sha"](data))


if __name__ == "__main__":
    main()
