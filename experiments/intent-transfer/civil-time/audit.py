"""Independent expected-answer check using libc forward conversion on pinned TZif bytes."""
import calendar
from contextlib import contextmanager
import hashlib
import os
import time
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
FMT = "%Y-%m-%dT%H:%M"


def epoch(utc):
    return calendar.timegm(time.strptime(utc.removesuffix("Z"), FMT))


def format_utc(seconds):
    return "utc " + time.strftime(FMT + "Z", time.gmtime(seconds))


class ForwardAudit:
    def __init__(self, directory):
        self.directory = directory
        self.active_zone = None

    def activate(self, name):
        if name != self.active_zone:
            os.environ["TZ"] = ":" + str(self.directory / name)
            time.tzset()
            self.active_zone = name

    def local(self, name, seconds):
        self.activate(name)
        return time.strftime(FMT, time.localtime(seconds))

    @lru_cache(maxsize=128)
    def scan(self, name, wall):
        """Scan UTC minutes and compare what that physical instant displays locally."""
        self.activate(name)
        middle = epoch(wall)
        matches = []
        next_wall = None
        next_utc = None
        for seconds in range(middle - 18 * 3600, middle + 18 * 3600 + 60, 60):
            display = time.strftime(FMT, time.localtime(seconds))
            if display == wall:
                matches.append(seconds)
            elif display > wall and (next_wall is None or display < next_wall):
                next_wall, next_utc = display, seconds
        if next_wall is None:
            raise ValueError(f"UTC scan too small for {name} {wall}")
        return matches, next_utc

    def verify(self, case, key):
        context, intent = case["context"], key["intent"]
        begin = epoch(context["reference_utc"])
        probes = []
        if intent["basis"] == "elapsed":
            expected = format_utc(begin + intent["hours"] * 3600)
            assert not key["wall_probes"]
        else:
            anchor = intent["anchor"]
            infer_anchor = anchor == "auto" and context["travel"]
            if infer_anchor:
                names = [context["origin_zone"], context["destination_zone"]]
            else:
                names = [context[("origin" if anchor == "auto" else anchor) + "_zone"]]
            assert {p["zone"] for p in key["wall_probes"]} == set(names) - {None}
            alternatives = set()
            for p in key["wall_probes"]:
                name, wall = p["zone"], p["wall"]
                current_date, clock = self.local(name, begin).split("T")
                following_date = date.fromisoformat(current_date) + timedelta(days=1)
                target_clock = clock if intent["clock"] == "same" else intent["clock"]
                assert wall == f"{following_date}T{target_clock}", (case["id"], wall)
                matches, next_utc = self.scan(name, wall)
                if not matches:
                    expected = format_utc(next_utc) if intent["gap"] == "next_valid" else "ask gap"
                elif len(matches) == 1:
                    expected = format_utc(matches[0])
                elif intent["fold"]:
                    expected = format_utc(matches[-1] if intent["fold"] == "late" else matches[0])
                else:
                    expected = "ask fold"
                alternatives.add(expected)
                probe = {**p, "matching_utc": [format_utc(s)[4:] for s in matches]}
                if not matches:
                    probe["first_valid_utc"] = format_utc(next_utc)[4:]
                probes.append(probe)
            if infer_anchor and (None in names or len(alternatives) != 1):
                expected = "ask anchor"
            elif not infer_anchor and None in names:
                expected = "ask " + ("origin" if anchor == "auto" else anchor) + "_zone"
            else:
                expected, = alternatives
        assert expected == key["expected"], (case["id"], expected, key)
        return probes


@contextmanager
def pinned_auditor(provenance):
    """Extract only vetted zone paths and restore the previous process time zone."""
    previous = os.environ.get("TZ")
    archive_path = ROOT / "tzif-2026c.zip"
    assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == provenance["archive_sha256"]
    try:
        with TemporaryDirectory() as temporary, ZipFile(archive_path) as archive:
            directory = Path(temporary)
            assert set(archive.namelist()) == set(provenance["zones_sha256"])
            for name, digest in provenance["zones_sha256"].items():
                assert not Path(name).is_absolute() and ".." not in Path(name).parts
                data = archive.read(name)
                assert hashlib.sha256(data).hexdigest() == digest
                path = directory / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            yield ForwardAudit(directory)
    finally:
        if previous is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous
        time.tzset()


def verify_keys(cases_and_keys, provenance):
    with pinned_auditor(provenance) as auditor:
        return {case["id"]: auditor.verify(case, key) for case, key in cases_and_keys}
