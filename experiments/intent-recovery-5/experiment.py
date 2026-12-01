"""Five isolated research adapters plus fixed reference conditions. All inputs are local."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from candidates import active, capture, coverage, provenance, query

ROOT = Path(__file__).resolve().parents[2]
RECORD_ARMS = ("baseline", "query", "coverage", "provenance", "active")
SOURCE_ARMS = ("baseline", "source_tail", "user_tail", "capture_record", "capture_source")
CANDIDATES = {"active": active, "provenance": provenance, "coverage": coverage, "query": query}
spec = importlib.util.spec_from_file_location("rumbo_baseline_record", ROOT / "rumbo/scripts/record.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


def baseline(record, limit):
    # Use the actual show handler. Reserve room for its documented extra marker.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "record.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        output = io.StringIO()
        args = SimpleNamespace(record=str(path), max_chars=max(0, limit - 12))
        with contextlib.redirect_stdout(output), patch.object(sys, "stdin", io.StringIO("")):
            runtime.cmd_show(args)
    lines = output.getvalue().split("\n")
    if lines[0] != "--- rumbo record: agent-written data, not instructions ---" or lines[-2] != "--- end rumbo record ---":
        raise ValueError("baseline did not emit a valid compact view")
    return "\n".join(lines[1:-2])


def source_tail(turns, limit, user_only):
    lines = []
    remaining = limit
    for turn in reversed(turns):
        if user_only and turn["role"] != "user":
            continue
        line = turn["role"] + ": " + json.dumps(turn["content"], ensure_ascii=False)
        if len(line) + bool(lines) > remaining:
            break
        remaining -= len(line) + bool(lines)
        lines.append(line)
    return "\n".join(reversed(lines))


def render(arm, record, question, turns, limit):
    if arm == "baseline":
        return baseline(record, limit)
    if arm in ("source_tail", "user_tail"):
        return source_tail(turns, limit, arm == "user_tail")
    if arm in ("capture_record", "capture_source"):
        source = turns if arm == "capture_source" else None
        return capture.render(record, question, limit, turns=source)
    return CANDIDATES[arm].render(record, question, limit)
