"""Secondary annotated probe of historical changes in the pinned TZif files."""
import calendar
import csv
import gzip
import io
import json
import os
import re
import subprocess
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from audit import FMT, format_utc, pinned_auditor
from policy import schedule

ROOT = Path(__file__).resolve().parent
METHODS = ("fixed", "zoned_default", "grounded")


def transitions(path):
    # -V suppresses the unrepresentable sentinel dates printed by lowercase -v.
    captured = subprocess.run(["zdump", "-V", "-c", "1990,2026", str(path)], check=True,
                              capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
    previous = None
    for line in captured.stdout.splitlines():
        utc_text, local_text = line.removeprefix(str(path)).strip().split(" UT = ")
        offset = int(re.search(r"gmtoff=(-?\d+)$", local_text)[1])
        seconds = calendar.timegm(time.strptime(utc_text, "%a %b %d %H:%M:%S %Y"))
        if previous:
            earlier, old_offset = previous
            if seconds == earlier + 1 and old_offset != offset:
                yield seconds, old_offset, offset
        previous = seconds, offset


def context(auditor, name, target_wall):
    target_date = date.fromisoformat(target_wall[:10])
    previous = (target_date - timedelta(days=1)).isoformat() + "T12:00"
    matches, _ = auditor.scan(name, previous)
    assert len(matches) == 1, (name, previous, matches)
    return {"reference_utc": format_utc(matches[0])[4:], "origin_zone": name,
            "destination_zone": None, "travel": False}


def civil(wall, fold=None, gap=None):
    return {"basis": "civil", "anchor": "auto", "clock": wall[-5:], "fold": fold, "gap": gap}


def run_sweep(provenance):
    byte_stream = io.BytesIO()
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["zone", "change_utc", "old_offset_sec", "new_offset_sec", "probe",
                     "reference_utc", "civil_target", "expected", *METHODS])
    summary = {"years_inclusive": [1990, 2025], "transitions": 0, "zones": {},
               "delta_minutes": {}, "probes": {}, "exact": dict.fromkeys(METHODS, 0)}
    shifts = Counter()
    with pinned_auditor(provenance) as auditor:
        for name in sorted(provenance["zones_sha256"]):
            in_zone = 0
            for change, before, after in transitions(auditor.directory / name):
                delta = after - before
                assert change % 60 == before % 60 == after % 60 == 0
                shifts[delta // 60] += 1
                in_zone += 1
                # A point inside the repeated or skipped interval, expressed as civil digits.
                middle = change + min(before, after) + (abs(delta) // 120 * 60)
                wall = time.strftime(FMT, time.gmtime(middle))
                week_wall = time.strftime(FMT, time.gmtime(middle - 7 * 86400))
                around, week = context(auditor, name, wall), context(auditor, name, week_wall)
                kind = "gap" if delta > 0 else "fold"
                matches, replacement = auditor.scan(name, wall)
                if kind == "gap":
                    assert matches == [] and replacement == change
                    explicit = civil(wall, gap="next_valid")
                    resolved = format_utc(change)
                else:
                    assert matches == [middle - before, middle - after]
                    explicit = civil(wall, fold="late")
                    resolved = format_utc(middle - after)
                ordinary, _ = auditor.scan(name, week_wall)
                assert len(ordinary) == 1, (name, week_wall)
                reference = calendar.timegm(time.strptime(around["reference_utc"], FMT + "Z"))
                probes = [
                    (kind + "_unspecified", around, wall, civil(wall), "ask " + kind),
                    (kind + "_resolved", around, wall, explicit, resolved),
                    ("elapsed", around, "", {"basis": "elapsed", "hours": 24}, format_utc(reference + 86400)),
                    ("week_before", week, week_wall, civil(week_wall), format_utc(ordinary[0])),
                ]
                for probe, ctxt, target, slots, expected in probes:
                    outputs = [schedule(ctxt, slots, method) for method in METHODS]
                    writer.writerow([name, format_utc(change)[4:], before, after, probe,
                                     ctxt["reference_utc"], target, expected, *outputs])
                    scores = summary["probes"].setdefault(probe, {"cases": 0, **dict.fromkeys(METHODS, 0)})
                    scores["cases"] += 1
                    for method, actual in zip(METHODS, outputs, strict=True):
                        scores[method] += actual == expected
                        summary["exact"][method] += actual == expected
            summary["zones"][name] = in_zone
            summary["transitions"] += in_zone
    summary["delta_minutes"] = dict(sorted(shifts.items()))
    with gzip.GzipFile(filename="", mode="wb", fileobj=byte_stream, mtime=0) as z:
        z.write(buffer.getvalue().encode())
    return byte_stream.getvalue(), json.dumps(summary, indent=2) + "\n"
