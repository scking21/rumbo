"""Frozen public-turn reader and three one-shot scheduling policies (Python 3.11+)."""
import re
from datetime import UTC, datetime, time, timedelta, timezone
from functools import cache
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)


def at_utc(value):
    return datetime.fromisoformat(value).astimezone(UTC)


@cache
def zone(name):
    with ZipFile(ROOT / "tzif-2026c.zip") as archive:
        return ZoneInfo.from_file(BytesIO(archive.read(name)), key=name)


def instant(dt):
    return "utc " + dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")


def read_turn(text):
    text = text.lower().replace("’", "'")
    numeric = re.search(r"\b(\d+|twenty[- ]four)\s*(?:hours?|hrs?|h)\b", text)
    if numeric:
        amount = numeric[1]
        hours = 24 if amount.startswith("twenty") else int(amount)
        return {"basis": "elapsed", "hours": hours}
    if not re.search(r"\btomorrow\b|\b(?:following|next) (?:day|morning)\b", text):
        return None
    mark = re.search(r"(?<!\d)([012]?\d):([0-5]\d)\s*(am|pm)?\b", text)
    simple = re.search(r"\b(1[0-2]|[1-9])\s*(am|pm)\b", text)
    if mark:
        hour, minute, meridiem = int(mark[1]), int(mark[2]), mark[3]
    elif simple:
        hour, minute, meridiem = int(simple[1]), 0, simple[2]
    elif re.search(r"\bsame\b|\bthis time\b", text):
        hour = minute = meridiem = None
    else:
        return None
    if hour is not None and meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + 12 * (meridiem == "pm")
    if hour is not None and hour > 23:
        return None
    clock = "same" if hour is None else f"{hour:02}:{minute:02}"
    if re.search(r"\b(?:destination|arrival|where (?:i|we) land)\b", text):
        anchor = "destination"
    elif re.search(r"\b(?:origin|departure|home time|where (?:i|we) leave)\b", text):
        anchor = "origin"
    else:
        anchor = "auto"
    if re.search(r"\b(?:first|earlier) (?:occurrence|reading|instance|one)\b", text):
        fold = "early"
    elif re.search(r"\b(?:second|later) (?:occurrence|reading|instance|one)\b", text):
        fold = "late"
    else:
        fold = None
    gap = "next_valid" if re.search(r"\b(?:first|next) (?:valid|real) (?:minute|time)\b", text) else None
    return {"basis": "civil", "anchor": anchor, "clock": clock, "fold": fold, "gap": gap}


def wall_candidates(wall, tz):
    possibilities = set()
    for fold in (0, 1):
        utc = wall.replace(tzinfo=tz, fold=fold).astimezone(UTC)
        if utc.astimezone(tz).replace(tzinfo=None) == wall:
            possibilities.add(utc)
    return sorted(possibilities)


def schedule_in_zone(reference, intent, tz, method):
    local = reference.astimezone(tz)
    clock = local.time() if intent["clock"] == "same" else time.fromisoformat(intent["clock"])
    wall = datetime.combine(local.date() + DAY, clock)
    if method == "fixed":
        return instant(wall.replace(tzinfo=timezone(local.utcoffset())))
    possibilities = wall_candidates(wall, tz)
    if not possibilities:
        if intent["gap"] == "next_valid":
            # This experiment uses minute precision and includes genuine clock gaps.
            for _ in range(2 * 24 * 60):
                wall += MINUTE
                possibilities = wall_candidates(wall, tz)
                if possibilities:
                    return instant(possibilities[0])
            raise ValueError("pinned transition exceeds the minute-search window")
        if method == "zoned_default":
            return instant(wall.replace(tzinfo=tz, fold=0))
        return "ask gap"
    if len(possibilities) == 2 and not intent["fold"] and method == "grounded":
        return "ask fold"
    return instant(possibilities[-1] if intent["fold"] == "late" else possibilities[0])


def schedule(context, intent, method):
    if intent is None:
        return "ask wording"
    reference = at_utc(context["reference_utc"])
    if intent["basis"] == "elapsed":
        return instant(reference + timedelta(hours=intent["hours"]))
    anchor = intent["anchor"]
    if anchor == "auto" and method == "grounded" and context["travel"]:
        names = [context["origin_zone"], context["destination_zone"]]
        if any(name is None for name in names):
            return "ask anchor"
        outcomes = {schedule_in_zone(reference, intent, zone(name), method) for name in names}
        if len(outcomes) == 1 and (names[0] == names[1] or next(iter(outcomes)).startswith("utc ")):
            return outcomes.pop()
        return "ask anchor"
    if anchor == "auto":
        anchor = "origin"
    name = context[anchor + "_zone"]
    if not name:
        return "ask " + anchor + "_zone"
    return schedule_in_zone(reference, intent, zone(name), method)
