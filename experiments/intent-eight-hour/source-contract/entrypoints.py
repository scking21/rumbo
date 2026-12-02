"""Exercise the pinned packages on an isolated, synthetic record and transcript."""
import argparse
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import zipfile

PIN = "38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
EVIDENCE = HERE / "evidence/entrypoints.json"
SESSION = "synthetic-bindery"
OBJECTIVE = "Choose bindery dates."
QUOTE = "Saturday."
ITEM = {"id": "I1", "text": "Record the chosen day", "quote": QUOTE,
        "ref": "E12", "scope": "bindery", "status": "preference", "replaces": []}
PYTHON = [sys.executable, "-I", "-S", "-B"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def export_source(destination):
    paths = ["LICENSE", "docs/reviewer-cases-local.json", "openai-plugin",
             "scripts/package_release.py", "rumbo/scripts/record.py",
             "rumbo/scripts/stop-gate.sh", "rumbo/hooks/hooks.json",
             "rumbo/tests/fixtures/transcript.jsonl", "rumbo/web/board.html"]
    top = subprocess.check_output(["git", "ls-tree", "--name-only", PIN + ":rumbo"], cwd=REPO, text=True)
    paths.extend("rumbo/" + name for name in top.splitlines() if name.endswith(".py"))
    data = subprocess.check_output(["git", "archive", PIN, "--", *paths], cwd=REPO)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile() or member.name.startswith("/") or ".." in Path(member.name).parts:
                raise ValueError(member.name)
            path = destination / member.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.extractfile(member).read())
            path.chmod(member.mode)


def run(command, cwd, env, stdin="", code=0):
    result = subprocess.run(command, cwd=cwd, env=env, input=stdin, capture_output=True,
                            text=True, timeout=30)
    output = dict(exit=result.returncode, stdout=result.stdout, stderr=result.stderr)
    if result.returncode != code:
        raise RuntimeError(output)
    return output


def synthetic_rows(source):
    # Replace only the content of the two repository fixture envelope shapes.
    lines = (source / "rumbo/tests/fixtures/transcript.jsonl").read_text().splitlines()
    def row(shape, words):
        result = json.loads(lines[shape])
        if shape == 0:
            result["message"]["content"] = words
        else:
            result["message"]["content"][0]["text"] = words
        return result
    return [row(0, OBJECTIVE), row(1, "When should we collect the paper?"), row(0, QUOTE),
            row(1, "When should the journals be delivered?"), row(0, QUOTE)]


def jsonl(rows):
    return "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows).encode()


def package(source, work, env):
    builder = source / "scripts/package_release.py"
    archive = work / "local.zip"
    run([*PYTHON, builder, "--kind", "local", "--output", archive], work, env)
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        bundle.extractall(work / "unpacked")
    plugin = work / "unpacked/rumbo"
    runtime = (plugin / "scripts/_commitments_record.py").read_bytes()
    assert runtime == (source / "rumbo/scripts/record.py").read_bytes()
    # Report actual pinned text for profiles that require other runtimes or
    # production attestations. Neither a remote package nor a service is started.
    lines = builder.read_text().splitlines()
    metadata = {
        "local_manifest_version": json.loads((plugin / ".codex-plugin/plugin.json").read_text())["version"],
        "local_zip_entries": len(names), "runtime_sha256": sha(runtime),
        "contains_commitments_skill": "rumbo/skills/commitments/SKILL.md" in names,
        "contains_hooks": any(name.startswith("rumbo/hooks/") for name in names),
        "hosted_and_sites_static_only": {
            "source": "scripts/package_release.py", "lines": {
                str(i): lines[i-1] for i in (169, 170, 171, 251, 252, 253, 254)}}}
    return plugin / "scripts/commitments.py", metadata


def masked_ledger(path):
    if not path.exists():
        return None
    ledger = json.loads(path.read_text())
    for entry in ledger["quotes"].values():
        datetime.date.fromisoformat(entry["seen"])
        entry["seen"] = "<wall date omitted>"
    return ledger


def exercise(work, source, wrapper, env, transcript, name):
    project = work / name
    project.mkdir()
    # Init and item editing match the local skill. Explicitly preserve workspace
    # hygiene within this throwaway project so init stays silent.
    (project / ".gitignore").write_text(".rumbo/\n")
    record = project / ".rumbo/record.json"
    def cli(action, *args, stdin="", code=0):
        return run([*PYTHON, wrapper, action, "--record", record, *args], project, env, stdin, code)
    initialized = cli("init", "--objective", "Plan bindery work", "--quote", "-", stdin=OBJECTIVE + "\n")
    created = json.loads(record.read_bytes())
    data = dict(created, items=[ITEM])
    record.write_text(json.dumps(data, indent=2) + "\n")
    before = record.read_bytes()
    codex = {"init": initialized, "initialized_record": created, "check": cli("check"),
             "lookup": cli("lookup", "--item", "I1"),
             "attempt_transcript": cli("check", "--transcript", "synthetic.jsonl", code=2)}
    assert "unrecognized arguments: --transcript synthetic.jsonl" in codex["attempt_transcript"]["stderr"]
    assert record.read_bytes() == before
    ledger_path = record.parent / "verified-quotes.json"
    codex["ledger_created"] = ledger_path.exists()
    payload = {"session_id": SESSION}
    if transcript is not None:
        payload["transcript_path"] = str(transcript)
    hook = json.loads((source / "rumbo/hooks/hooks.json").read_text())["hooks"]["Stop"][0]["hooks"][0]["command"]
    hook_env = dict(env, CLAUDE_PLUGIN_ROOT=str(source / "rumbo"), CLAUDE_PROJECT_DIR=str(project),
                    RUMBO_STATE_DIR=str(project / "hook-state"))
    stop = run(["/bin/sh", "-c", hook], project, hook_env, json.dumps(payload))
    assert record.read_bytes() == before
    return {"record_sha256": sha(before), "transcript_sha256": sha(transcript.read_bytes()) if transcript else None,
            "hook_command": hook, "codex": codex, "stop": stop, "ledger": masked_ledger(ledger_path)}


def collect(work):
    source = work / "source"
    export_source(source)
    home = work / "synthetic-home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "NO_COLOR": "1",
           "COLUMNS": "80", "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    wrapper, packaged = package(source, work, env)
    rows = synthetic_rows(source)
    full = work / "supplied.jsonl"
    full.write_bytes(jsonl(rows))
    absent = work / "quote-absent.jsonl"
    absent.write_bytes(jsonl([rows[0], rows[1], rows[3]]))
    worlds = {}
    for name, path, target in (("first_reply", full, 3), ("second_reply", full, 5),
                               ("quote_absent", absent, None), ("path_absent", None, None)):
        observed = exercise(work, source, wrapper, env, path, name)
        worlds[name] = {"truth_jsonl_line_1_based": target, "observed": observed}
    assert worlds["first_reply"]["observed"] == worlds["second_reply"]["observed"]
    return {"pin": PIN, "fixture_templates": "rumbo/tests/fixtures/transcript.jsonl:1-2",
            "synthetic_transcript": rows, "quote_absent_source_lines_1_based": [1, 2, 4],
            "packaging": packaged, "worlds": worlds}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "replay"))
    parser.add_argument("--scratch", type=Path, help="Existing parent for a temporary replay directory")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="source-entries-", dir=args.scratch) as temp:
        result = collect(Path(temp))
    data = (json.dumps(result, indent=2, ensure_ascii=True, sort_keys=True) + "\n").encode()
    if args.mode == "capture":
        EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
        with EVIDENCE.open("xb") as target:
            target.write(data)
    elif EVIDENCE.read_bytes() != data:
        raise SystemExit("Entry-point replay differs from saved evidence")
    print(sha(data))


if __name__ == "__main__":
    main()
