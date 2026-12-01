"""Exercise Rumbo's two local adapters on one synthetic decision record."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


MAIN = "33e4da4068c4a71cf58c879240cd188bbf48e7ea"
HEALTH = ("Across every track, find the three most impactful submissions. "
          "Earlier filing wins any ties on that list. Of the three, give me just the health IDs.")
CLIMATE = ("Give me the two cheapest climate proposals. Anyone tied at the cutoff comes along with them, "
           "provided we can seat the whole group.")


def run(argv, cwd, env, payload=None, code=0):
    proc = subprocess.run(argv, cwd=cwd, env=env, text=True, input=payload or "",
                          capture_output=True, timeout=30)
    if proc.returncode != code:
        raise RuntimeError(f"{argv!r} returned {proc.returncode}\n{proc.stderr}\n{proc.stdout}")
    return proc.stdout


def record_fixture():
    items = [
        {"id": "D0", "status": "draft", "scope": "health board", "text": "Explore choosing within health.",
         "quote": "Try a draft ranking within health first."},
        {"id": "D1", "status": "commitment", "scope": "health board", "text": "Rank the three proposals.",
         "quote": HEALTH, "ref": "synthetic-turn-3", "replaces": ["D0"]},
        {"id": "D2", "status": "uncertain", "scope": "climate board", "text": "One climate seat is undecided.",
         "quote": CLIMATE, "ref": "synthetic-turn-4"},
    ]
    outcomes = [
        {"id": "health", "text": "Report health IDs", "owner": "editor",
         "acceptance": "List the qualifying IDs", "status": "runnable", "next_action": "Prepare the health IDs"},
        {"id": "climate", "text": "Resolve final climate seat", "owner": "organizer",
         "acceptance": "Identify the final climate proposal", "status": "blocked",
         "blocker": "P267 and P591 tie for one remaining seat", "restart_trigger": "Organizer chooses a proposal"},
    ]
    return {"version": 1, "objective": {"text": "Prepare two independent shortlists.",
            "quote": "Prepare the two shortlists separately."}, "target": "showcase boards",
            "items": items, "outcomes": outcomes, "checks": []}


def crowded(fixture):
    for index in range(1, 27):
        fixture["items"].append({"id": f"A{index:02d}", "status": "preference",
                                 "scope": f"appendix {index}",
                                 "text": f"Use the reviewed template to prepare appendix {index}.",
                                 "quote": f"I prefer the reviewed template for appendix {index}."})


def score_view(output):
    """Count exact decoded quote lines and complete status/ID prefixes."""
    quotes = {}
    visible = set()
    for line in output.splitlines():
        match = re.fullmatch(r"Recorded quote (D[012]): (.+)", line)
        if match:
            quotes[match[1]] = json.loads(match[2])
        decision = re.match(r"^\[(commitment|draft|uncertain)\] (D[012]) ", line)
        if decision:
            visible.add((decision[1], decision[2]))
    return {"output_chars_including_framing": len(output),
            "output_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest(),
            "health_quote": quotes.get("D1") == HEALTH, "climate_quote": quotes.get("D2") == CLIMATE,
            "current_health_id": ("commitment", "D1") in visible, "current_climate_id": ("uncertain", "D2") in visible,
            "prior_draft_visible": ("draft", "D0") in visible}


def evaluate(repo, work):
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(repo / "rumbo"), CLAUDE_PROJECT_DIR=str(work / "project"),
               RUMBO_STATE_DIR=str(work / "state"), PYTHONDONTWRITEBYTECODE="1")
    archive = work / "package.zip"
    run([sys.executable, "-B", str(repo / "scripts/package_release.py"), "--kind", "local",
         "--output", str(archive)], work, env)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(work / "package")
    codex = work / "package/rumbo/scripts/commitments.py"
    canonical = repo / "rumbo/scripts/record.py"
    assert canonical.read_bytes() == codex.with_name("_commitments_record.py").read_bytes()
    project = work / "project"
    record = project / ".rumbo/record.json"
    record.parent.mkdir(parents=True)
    codex_command = [sys.executable, "-B", str(codex)]
    claude_command = [sys.executable, "-B", str(canonical)]
    show_hook = [str(repo / "rumbo/scripts/show.sh")]
    kwargs = dict(cwd=work, env=env)
    compact_input = json.dumps({"source": "compact", "session_id": "showcase-smoke"})
    fixture = record_fixture()

    def cli(command, verb, *extra, code=0):
        return run(command + [verb, "--record", str(record), *extra], code=code, **kwargs)

    results = {}
    for variant in ("small", "crowded"):
        if variant == "crowded":
            crowded(fixture)
        record.write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
        initial = record.read_bytes()
        assert cli(codex_command, "validate").strip() == "RECORD_OK"
        claude_view = run(show_hook, payload=compact_input, **kwargs)
        views = dict(claude_compact_1500=claude_view,
                     codex_show_1500=cli(codex_command, "show"),
                     codex_show_3000=cli(codex_command, "show", "--max-chars", "3000"))
        results[variant] = {name: score_view(view) for name, view in views.items()}
        for name in views:
            r = results[variant][name]
            expected = (True, True) if variant == "small" else (name == "codex_show_3000", False)
            assert (r["health_quote"], r["climate_quote"]) == expected, (variant, name, r)
            assert r["current_health_id"] and r["current_climate_id"] and not r["prior_draft_visible"]
        for command in (claude_command, codex_command):
            exact = cli(command, "lookup", "--item", "D1")
            exact_row = json.loads(exact.splitlines()[1])
            assert exact_row["recorded_quote"] == HEALTH and exact_row["summary"] == fixture["items"][1]["text"]
            assert exact_row["current"] and exact_row["replaces"] == ["D0"]
            assert exact_row["scope"] == "health board" and exact_row["ref"] == "synthetic-turn-3"
            by_phrase = cli(command, "lookup", "--question", "What decides filing ties?")
            assert any(json.loads(line).get("recorded_quote") == HEALTH for line in by_phrase.splitlines()[1:-1])
            by_question = cli(command, "lookup", "--question", "What replaced D0?")
            assert any(json.loads(line).get("recorded_quote") == HEALTH for line in by_question.splitlines()[1:-1])
            old = cli(command, "lookup", "--item", "D0")
            assert not json.loads(old.splitlines()[1])["current"] and json.loads(old.splitlines()[1])["replaced_by"] == ["D1"]
            open_row = cli(command, "lookup", "--item", "D2")
            assert json.loads(open_row.splitlines()[1])["recorded_quote"] == CLIMATE
            handoff = json.loads(cli(command, "handoff", "--root", str(project), code=1))
            assert handoff["status"] == "CONTINUE"
            health, climate = handoff["outcomes"]
            assert health["effective_status"] == "runnable" and climate["effective_status"] == "blocked"
            assert climate["restart_trigger"] == fixture["outcomes"][1]["restart_trigger"]
            assert handoff["record_sha256"] == hashlib.sha256(initial).hexdigest()
        assert initial == record.read_bytes()
    return {"main_sha": MAIN, "synthetic_record": results,
            "both_adapters_both_variants": {"full_quotes_by_id": ["D1", "D2"], "previous_to_current": "D0->D1",
            "handoff": "CONTINUE", "health": "runnable", "climate": "blocked", "record_bytes_preserved": True}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Clean checkout of pinned main.")
    parser.add_argument("--work-dir", type=Path, help="Parent directory for the transient synthetic project.")
    args = parser.parse_args()
    repo = args.repo.resolve()
    sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    if sha != MAIN:
        parser.error(f"Expected {MAIN}, found {sha}")
    with tempfile.TemporaryDirectory(prefix="product-smoke-", dir=args.work_dir) as temp:
        print(json.dumps(evaluate(repo, Path(temp).resolve()), indent=2))


if __name__ == "__main__":
    main()
