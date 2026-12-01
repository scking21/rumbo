"""Replay the frozen qualifier repair and publish raw views plus strict and syntax-aware scores."""
from contextlib import nullcontext
import copy
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import holdout
import qualifier_repair
from experiment import render
from fixtures.hard_cases import build_cases as hard_cases
from fixtures.reader_cases import build_cases as original_cases

ORIGINAL_FIELDS = holdout.source_fields
# The frozen grader predates these two ID-labeled, multi-excerpt formats.
EXCERPTS = re.compile(
    r"^(?:([\w.-]+) user excerpts |"
    r"Read the full quote for ([\w.-]+) before deciding\. (?:Historical record\. )?Recorded excerpts )"
)


def with_excerpt_syntax(line):
    match = EXCERPTS.match(line)
    if match is None:
        yield from ORIGINAL_FIELDS(line)
        return
    row_id = match[1] or match[2]
    decoder = json.JSONDecoder()
    remaining = line[match.end():]
    while remaining.startswith('"'):
        part, end = decoder.raw_decode(remaining)
        yield row_id, None, part
        remaining = remaining[end:]
        if not remaining.startswith(" … "):
            break
        remaining = remaining[3:]


def view_for(method, record, question, cap):
    if method == "repair":
        return qualifier_repair.render(record, question, cap)
    return render(method, record, question, [], cap)


def unchanged_record_views(cases):
    return {c["id"]: view_for("provenance", c["record"], c["question"], 1500) ==
            view_for("repair", c["record"], c["question"], 1500)
            for c in cases if c["group"] == "record"}


def main():
    expected = json.loads((here / "holdout-freeze.json").read_text())
    if json.loads(json.dumps(holdout.freeze())) != expected:
        raise ValueError("holdout changed")
    repair_sha = hashlib.sha256((here / "qualifier_repair.py").read_bytes()).hexdigest()
    if repair_sha != "9261eed489961eb3335fba409c1879e6637f816a535acfa2639cd428267ce1de":
        raise ValueError("repair changed")
    holdout.self_check()
    cases = holdout.build_cases()
    summary = {"repair_sha256": repair_sha, "methods": {}}
    output = here / "holdout-views.jsonl.gz"
    with output.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as archive:
        for method in ("baseline", "active", "provenance", "repair"):
            views = {}
            for case in cases:
                for cap in holdout.ALL_CAPS:
                    record = copy.deepcopy(case["record"])
                    text = view_for(method, record, case["question"], cap)
                    if case["record"] != record:
                        raise ValueError("renderer mutated the input")
                    views[case["id"], case["side"], cap] = text
            metrics = {}
            for version in ("frozen", "with_excerpt_syntax"):
                context = patch.object(holdout, "source_fields", with_excerpt_syntax) if version == "with_excerpt_syntax" else nullcontext()
                with context:
                    outcome = holdout.score_views(views)
                metrics[version] = outcome["by_cap"]
                if version == "with_excerpt_syntax":
                    for result in outcome["details"]:
                        cap = result["cap"]
                        for side, score in enumerate(result["sides"]):
                            event = dict(method=method, id=result["id"], side=side, cap=cap,
                                         view=views[result["id"], side, cap], score=score)
                            archive.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
            summary["methods"][method] = metrics
    summary["same_as_original_blind_view"] = {
        "first": unchanged_record_views(original_cases()),
        "hard": unchanged_record_views(hard_cases())
    }
    (here / "holdout-results.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
