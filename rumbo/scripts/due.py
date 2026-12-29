"""The day a decision comes back or is due: "hold off until Monday", "finish by the 22nd".

read_due() reads that day from the user's sentence when it is proposed, while "Monday" still has one meaning, and an
item keeps it as "due" (YYYY-MM-DD). due_lines() tells the agent, once per session, what has come due since.
"""
import calendar
import datetime
import re

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
NUMBERS = dict({word: n for n, word in enumerate(("one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                                                  "ten"), 1)}, a=1, an=1)
NUMBERS["a couple of"] = 2
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|"
          r"nov(?:ember)?|dec(?:ember)?)")
_COUNT = r"(?P<%s>\d{1,3}|a couple of|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
WHEN = re.compile(
    r"\b(?:(?P<iso>\d{4}-\d{2}-\d{2})"
    r"|(?P<month>" + _MONTH + r")\.? (?P<day>\d{1,2})(?:st|nd|rd|th)?(?:,? (?P<year>\d{4}))?"
    r"|(?:the )?(?P<day2>\d{1,2})(?:st|nd|rd|th)?(?: of)? (?P<month2>" + _MONTH + r")\b\.?(?:,? (?P<year2>\d{4}))?"
    r"|the (?P<nth>\d{1,2})(?:st|nd|rd|th)"
    r"|(?:(?P<next>next|this|this coming|the following) )?(?P<weekday>" + "|".join(DAYS) + r")"
    r"|(?P<word>today|tonight|tomorrow|next week|next month|(?:the )?end of (?:the |this )?(?:day|week|month|year))"
    r"|(?<=until )(?P<bare>" + _MONTH + r")(?! \d)|(?<=till )(?P<bare2>" + _MONTH + r")(?! \d)"
    r"|in " + _COUNT % "count" + r" (?P<unit>day|week|month)s?)(?!\w|-\d)", re.I)
# "Wait two weeks", "hold it for three days"
WAIT = re.compile(r"\b(?:wait|hold|hold off|pause|park|postpone|delay)\b[^,;.?!]{0,30}?\b" + _COUNT % "count" +
                  r" (?P<unit>day|week|month)s?\b"
                  r"|(?:n't|\bnot) (?:\w+ )?(?:merge|deploy|ship|release|publish|touch|start|change|delete|remove|send|book)\b[^,;.?!]{0,40}? for " + _COUNT % "count2" +
                  r" (?P<unit2>day|week|month)s?\b", re.I)
SURE = re.compile(r"\b(?:by|before|until|till?|no later than|not before|due(?: on| by)?|deadline(?: is| of|:)?(?: on)?|"
                  r"no sooner than|as of|starting(?: on)?|(?:closes?|ends?|expires?|opens?|starts?|lands?)(?: on)?)(?: the)?\s*$", re.I)
MOVED = re.compile(r"\b(?:postpone|push|move|slip|delay|reschedule|bring|shift|defer|change|set)\b.*\bto\s*$", re.I)
KEPT = re.compile(r"\b(?:leave|save|keep|park|schedule|plan|wait|hold|book)\b.*\bfor\s*$", re.I)
ACTION = re.compile(r"(?:^|[,;:.]\s+)(?:(?:please|let'?s|we'?ll|i'?ll|we|and|then|so|but|just|ok(?:ay)?,?)\s+)*(?:do (?:the|it|this|that)|pick|decide|ask|check|call|email|send|ship|publish|release|"
                    r"start|finish|meet|book|remind|follow up|review|tag|launch|merge|deploy|land|demo|submit|deliver|go live|"
                    r"come back|return|revisit|look at|hand in|present|renew|pay)\b"
                    r"|\b(?:come back to|remind me|(?:must|has to|have to|needs? to) (?:go out|ship|be (?:done|out|ready|finished)))\b",
                    re.I)
NO_DAY = re.compile(r"\?\s*$|^(?:we|they|he|she|i) (?:decided|agreed|chose|met|said|shipped|released)\b", re.I)


def _months_on(day, count):
    month = day.month - 1 + count
    year, month = day.year + month // 12, month % 12 + 1
    return datetime.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _day(match, said, back):
    """The date a match names, seen from the day it was said, or None. back: the wait ends then, so not today."""
    part = match.groupdict()
    if part["iso"]:
        return datetime.date.fromisoformat(part["iso"])
    month, number = part["month"] or part["month2"], part["day"] or part["day2"]
    if part["bare"] or part["bare2"]:  # "until June"
        month, number = part["bare"] or part["bare2"], 1
    if month:
        month = MONTHS.index(month[:3].lower()) + 1
        year = part["year"] or part["year2"]
        if year:
            return datetime.date(int(year), month, int(number))
        day = datetime.date(said.year, month, int(number))
        # "January 15" said in December is next month's; "December 5" said on the 29th was three weeks ago.
        return day if day >= said else datetime.date(said.year + 1, month, int(number)) if (said - day).days > 183 else None
    if part["nth"]:
        number = int(part["nth"])
        for ahead in range(3):
            first = _months_on(said.replace(day=1), ahead)
            if number <= calendar.monthrange(first.year, first.month)[1] and first.replace(day=number) >= said:
                return first.replace(day=number)
        return None
    if part["weekday"]:
        ahead = DAYS.index(part["weekday"].lower()) - said.weekday()
        if (part["next"] or "").lower() in ("next", "the following"):
            return said + datetime.timedelta(ahead + 7)
        return said + datetime.timedelta(ahead + 7 if ahead < 0 or (ahead == 0 and back) else ahead)
    if part["count"]:
        return _after(said, part["count"], part["unit"])
    word = part["word"].lower()
    if word in ("today", "tonight") or word.endswith("day"):
        return said
    if word == "tomorrow":
        return said + datetime.timedelta(1)
    if word == "next week":
        return said + datetime.timedelta(7 - said.weekday())
    if word == "next month":
        return _months_on(said.replace(day=1), 1)
    if word.endswith("week"):
        return said + datetime.timedelta(max(0, 4 - said.weekday()))
    if word.endswith("year"):
        return datetime.date(said.year, 12, 31)
    return said.replace(day=calendar.monthrange(said.year, said.month)[1])


def _after(said, count, unit):
    count = NUMBERS.get(count.lower()) or int(count)
    if unit.lower() == "month":
        return _months_on(said, count)
    return said + datetime.timedelta(count * (7 if unit.lower() == "week" else 1))


def read_due(sentence, said, status="commitment"):
    """The day that a sentence said on the date said puts something off to or sets for it, or None."""
    text = " ".join(sentence.replace("\u2019", "'").split())
    if NO_DAY.search(text):
        return None
    try:
        for match in WHEN.finditer(text):
            before = text[:match.start()]
            word = (match.group("word") or "").lower()
            back = status == "deferred" or bool(re.search(r"\b(?:until|till?|not before)(?: the)?\s*$", before, re.I))
            if SURE.search(before) or MOVED.search(before) or KEPT.search(before) or ACTION.search(before) or (
                    status == "deferred" and match.group("next")) or (word in ("next week", "next month", "tomorrow")
                                                                      and status == "deferred"):
                day = _day(match, said, back)
                return day if day and said <= day <= said + datetime.timedelta(1830) else None
        wait = WAIT.search(text)
        return _after(said, wait.group("count") or wait.group("count2"),
                      wait.group("unit") or wait.group("unit2")) if wait else None
    except ValueError:  # February 30
        return None


SHOWN = 5
LATE_DAYS = 14   # a due day longer ago than this is history, unless it put something off
SOON_DAYS = 1


def day_text(day):
    """2027-01-04 as "Mon 2027-01-04": the weekday lets the agent see a misread date."""
    return "%s %s" % (DAYS[day.weekday()][:3].capitalize(), day.isoformat())


def due_items(record, today):
    """(day, item) for each live item whose day has come, or is tomorrow for one that is not put off; soonest last
    passed first."""
    items = record.get("items") or []
    replaced = {ref for item in items for ref in item.get("replaces") or []}
    out = []
    for item in items:
        if not item.get("due") or item.get("status") in ("done", "rejected") or item.get("id") in replaced:
            continue
        day = datetime.date.fromisoformat(item["due"])
        ahead = (day - today).days
        if ahead <= 0 if item["status"] == "deferred" else -LATE_DAYS <= ahead <= SOON_DAYS:
            out.append((day, item))
    return sorted(out, key=lambda pair: pair[0], reverse=True)


def due_lines(record, today, seen, R):
    """(lines for the prompt hook, keys of what they tell) for the items due and not in seen."""
    keys, lines = [], []
    for day, item in due_items(record, today):
        ahead = (day - today).days
        key = "%s@%s%s" % (item["id"], day.isoformat(), "" if ahead > 0 else "!")  # told again on the day itself
        if key in seen:
            continue
        keys.append(key)
        when = {0: "today", 1: "tomorrow", -1: "yesterday"}.get(ahead, "%d days ago" % -ahead)
        said = "was put off until" if item["status"] == "deferred" else "is due" if ahead >= 0 else "was due"
        lines.append("- %s %s %s (%s): %s" % (item["id"], said, day_text(day), when, R._summary_field(item["text"])[:200]))
    if len(lines) > SHOWN:
        lines = lines[:SHOWN] + ["- and %d more" % (len(lines) - SHOWN)]
    return ([DUE_HEAD] + lines if lines else []), keys


DUE_HEAD = ("rumbo: the day of these decisions has come. Remind the user of them in one line of your answer, and record "
            "what they say (a new due day, done, or dropped):")
