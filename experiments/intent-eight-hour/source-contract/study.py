"""Capture or replay every registered archive transformation and source decision."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bank import FORMATS, SCENARIOS, TARGETS, make_source
from resolve import METHODS, read_archive, resolve

HERE = Path(__file__).resolve().parent


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def score(line, sidecar, target):
    if line is None:
        return "abstained"
    if sidecar.get(line) == target:
        return "correct"
    return "wrong"


def collect(work):
    outputs = {}
    observations = []
    registry = {}
    manifest = []
    for fmt in FORMATS:
        _, _, _, _, receipts = make_source(fmt, "original")
        registry[fmt] = receipts
        known_files = {}
        for scenario in SCENARIOS:
            relative, raw, hook, sidecar, _ = make_source(fmt, scenario)
            path = work / scenario / relative
            source_file = None
            if raw is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                digest = hashlib.sha256(raw).hexdigest()
                source_file = known_files.setdefault(digest, f"archives/{fmt}/{scenario}.jsonl")
                outputs[source_file] = raw
            archive = read_archive(path, fmt, hook_session=hook)
            manifest.append({"format": fmt, "scenario": scenario, "supplied_path": relative,
                             "fixture": source_file, "hook_session": hook, "truth_by_line": sidecar})
            for target in TARGETS:
                quote = receipts[target]["quote"]
                pointer_source = target
                if scenario == "substituted-pointer":
                    pointer_source = {"first": "second", "second": "first"}.get(target, target)
                for method in METHODS:
                    pointer = None
                    if method in {"native", "position"} and scenario != "missing-pointer":
                        pointer = receipts[pointer_source][method]
                    chosen = resolve(method, archive, quote, pointer)
                    truth = next((n for n, label in sidecar.items() if label == target), None)
                    observations.append({
                        "format": fmt, "scenario": scenario, "target": target, "method": method,
                        "truth_line": truth, "returned_line": chosen, "outcome": score(chosen, sidecar, target),
                    })
    assert len(observations) == len(FORMATS) * len(SCENARIOS) * len(TARGETS) * len(METHODS)
    summary = {}
    for name, fields in (("by_condition", ("scenario", "method")), ("by_format", ("format", "method")),
                         ("by_format_condition", ("format", "scenario", "method"))):
        grouped = {}
        for r in observations:
            level = grouped
            for field in fields[:-1]:
                level = level.setdefault(r[field], {})
            counts = level.setdefault(r[fields[-1]], Counter(correct=0, wrong=0, abstained=0, available=0))
            counts[r["outcome"]] += 1
            counts["available"] += int(r["truth_line"] is not None)
        summary[name] = grouped
    outputs["summary.json"] = json_bytes(summary)
    outputs["manifest.json"] = json_bytes(manifest)
    outputs["receipts.json"] = json_bytes(registry)
    outputs["actions.jsonl"] = b"".join((json.dumps(r, sort_keys=True) + "\n").encode() for r in observations)
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "replay"))
    parser.add_argument("--scratch", type=Path, help="Temporary directory parent")
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.scratch) as directory:
        outputs = collect(Path(directory))
    root = HERE / "evidence"
    if args.mode == "capture":
        if any((root / name).exists() for name in outputs):
            raise SystemExit("A first observation already exists")
        for name, raw in outputs.items():
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as file:
                file.write(raw)
    else:
        diffs = [k for k, v in outputs.items() if (root / k).read_bytes() != v]
        if diffs:
            raise SystemExit("Replay mismatch: " + ", ".join(diffs))
    print(f"{len(outputs)} files; {len(outputs['actions.jsonl'].splitlines())} source decisions")


if __name__ == "__main__":
    main()
