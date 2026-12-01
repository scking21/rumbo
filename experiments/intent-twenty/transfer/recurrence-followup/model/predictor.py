"""Frozen copy of the published lane 06 readers' calendar grammar and arithmetic."""

import calendar
import re
from datetime import date, timedelta

DAY = timedelta(days=1)
WEEKDAYS = tuple(calendar.day_name)
ISODATE = r"\d{4}-\d{2}-\d{2}"


def iso(d):
    return d.isoformat()


def open_dates(dates):
    return {"action": "list", "dates": [iso(d) for d in dates]}


def read_cadence(text):
    """Shared calendar grammar. Flat and scoped readers differ in binding clauses to this rule."""
    month_day = re.search(r"\bday (\d{1,2})\b", text)
    if month_day:
        clip = any(term in text for term in ("shorter month", "too short", "month end"))
        return ("month_day", int(month_day[1]), clip)
    if "final calendar day" in text or "last day of every month" in text:
        return ("month_end",)
    ordinal = re.search(r"\b(first|second|third|fourth|last) ("+"|".join(x.lower() for x in WEEKDAYS)+r")\b", text)
    if ordinal and "month" in text:
        return ("weekday", {"first":1, "second":2, "third":3, "fourth":4, "last":-1}[ordinal[1]],
                WEEKDAYS.index(ordinal[2].title()))
    if any(s in text for s in ("every two weeks", "fortnightly", "every other", "alternating")):
        return ("interval", 14)
    if any(s in text for s in ("every four weeks", "every 28 days", "every fourth week")):
        return ("interval", 28)
    return None


def interval_dates(anchor, step, start, end):
    n = max(0, ((start-anchor).days+step-1)//step)
    first = anchor + timedelta(days=n*step)
    return [first + timedelta(days=i) for i in range(0,(end-first).days+1,step)]


def monthly_dates(cadence, start, end):
    results = []
    y, m = start.year, start.month
    while (y,m) <= (end.year,end.month):
        first = date(y,m,1)
        nxt = date(y+int(m==12),m%12+1,1)
        last = nxt-DAY
        if cadence[0] == "month_day":
            number = min(cadence[1],last.day) if cadence[2] else cadence[1]
            due = (first+timedelta(days=number-1)) if number <= last.day else None
        elif cadence[0] == "month_end":
            due = last
        elif cadence[1] == -1:
            due = last-timedelta(days=(last.weekday()-cadence[2])%7)
        else:
            due = first+timedelta(days=(cadence[2]-first.weekday())%7 + 7*(cadence[1]-1))
        if due is not None and start <= due <= end:
            results.append(due)
        y,m = nxt.year,nxt.month
    return results


def bound_date(text, prefixes):
    found = re.search(r"(?:" + prefixes + r")\s+(" + ISODATE + r")\b", text)
    return date.fromisoformat(found[1]) if found else None


def _published(case, scoped=True):
    text = case["request"].lower()
    start,end = map(date.fromisoformat,case["window"])
    cadence = read_cadence(text)
    if cadence is None:
        return {"action":"clarify"}
    excluded = bound_date(text, "skip|omit")
    through = bound_date(text, "through|up to and including")
    before = bound_date(text, "stop before|end prior to")
    if through:
        end = min(end,through)
    if before:
        end = min(end,before-DAY)
    if cadence[0] == "interval":
        if scoped:
            anchor = bound_date(text, "starting on|with a due date of|anchored on")
        else:
            date_mention = re.search(ISODATE,text)
            anchor = date.fromisoformat(date_mention[0]) if date_mention else None
        if anchor is None:
            dues = [date.fromisoformat(e["date"]) for e in case["history"] if e["type"]=="due"]
            if not dues:
                return {"action":"clarify"}
            anchor = max(dues)
        dates = interval_dates(anchor,cadence[1],start,end)
        move = re.search(r"(?:move|reschedule) ("+ISODATE+r") (?:to|for) ("+ISODATE+r")",text)
        if move:
            old,new = map(date.fromisoformat,move.groups())
            if scoped:
                dates = [d for d in dates if d < old] + interval_dates(new,cadence[1],max(start,new),end)
            else:
                dates = sorted([d for d in dates if d != old] + ([new] if start <= new <= end else []))
    else:
        dates = monthly_dates(cadence,start,end)
    count = re.search(r"first (\d+) remaining",text)
    if count and not scoped:
        dates = dates[:int(count[1])]
    dates = [d for d in dates if d != excluded]
    if count and scoped:
        dates = dates[:int(count[1])]
    return open_dates(dates)


def baseline(case):
    """The published scoped candidate, the direct comparator for this repair."""
    return _published(case)


def legacy_baseline(case):
    """The original flat reader, retained for reproducing the published comparison."""
    return _published(case, scoped=False)


# Each expression identifies language about the scope of a single named edit.
_INSTANCE = r"(?:occurrence|instance|appointment|meeting|date|event|one|time|session|check|visit)"
_MOVE = re.compile(
    r"\b(?:move|reschedule|shift|postpone|bring forward|push back|switch|change)\s+"
    r"(?:(?:only|just|the|this|that|one|single|scheduled|originally|due|on|from|for|of|it|"
    + _INSTANCE + r")\s+){0,8}(?P<old>" + ISODATE + r")"
    r"(?:\s+(?:occurrence|instance|appointment|meeting|event|date|session))?\s+"
    r"(?:to|for|until|back to|forward to)\s+(?P<new>" + ISODATE + r")\b"
)
_NO_RESET = re.compile(
    r"\b(?:do not|don't|never|without|no|avoid)\s+"
    r"(?:(?:also|ever)\s+)?(?:re[- ]?anchor(?:ing)?|reset(?:ting)?|restart(?:ing)?|"
    r"rephas(?:e|ing)|shift(?:ing)?|mov(?:e|ing)|chang(?:e|ing)|reschedul(?:e|ing))\b"
)
_ONE_OFF = re.compile(
    r"\b(?:one[- ](?:off|time)|once[- ]only|just (?:this |that )?once|this once|"
    r"(?:only|just|solely) (?:(?:for|move|reschedule|shift) )?(?:this|that|one|a single|the single) "
    + _INSTANCE + r"|(?:this|that|one|single) " + _INSTANCE + r" (?:only|alone)|"
    r"only once|once only|only (?:the )?" + ISODATE + r"(?: " + _INSTANCE + r")?)\b"
)
_UNCHANGED = re.compile(
    r"\b(?:"
    r"(?:keep|retain|preserve|resume|follow|continue|return to|revert to|stay on|stick to|leave)\b"
    r"[^.;!?]{0,100}\b(?:original|usual|unchanged|unaffected|as (?:planned|scheduled|before|usual)|"
    r"in (?:place|phase)|as (?:they|it) (?:are|is|were|was)|as[- ]is|where they are|"
    r"the same (?:schedule|dates|weekdays))\b|"
    r"(?:rest|others?|other|subsequent|later|remaining|following|future|everything else)\b"
    r"[^.;!?]{0,80}\b(?:unchanged|unaffected|stay put|as (?:planned|scheduled|before|usual)|"
    r"original|usual|stay the same|remain the same|stay in place|remain in place)\b|"
    r"(?:keep|leave|retain) (?:all )?(?:the )?(?:other|subsequent|future|later|remaining) "
    r"(?:mondays|tuesdays|wednesdays|thursdays|fridays|saturdays|sundays)\b|"
    r"(?:keep|preserve|retain) (?:the |its )?(?:existing|current) "
    r"(?:calendar|pattern|cadence|sequence|schedule|phase)|"
    r"(?:resume|back to) (?:the )?(?:usual|normal|regular|previous) (?:schedule|cycle|cadence)|"
    r"everything else (?:stays|remains) (?:put|the same)|"
    r"(?:don't|do not|without) (?:touch(?:ing)?|affect(?:ing)?|alter(?:ing)?) "
    r"(?:any |the |all )?(?:other|rest|future|next|later|normal|regular|series|cadence|schedule)"
    r")\b"
)
_RESET = re.compile(
    r"\b(?:restart|reset|re[- ]?anchor|rephase)\b.{0,45}\b(?:cycle|cadence|phase|"
    r"schedule|series|pattern|intervals?|there|from)\b|"
    r"\b(?:count|measure|calculate|start) (?:all )?(?:future|subsequent|later|the next) "
    r"(?:intervals?|dates?|occurrences?) from\b"
)
_COUNT = re.compile(r"first (\d+) remaining")


def predict(case):
    """List civil due dates with explicit edits affecting only one occurrence."""
    text = case["request"].lower().replace("’", "'").replace("‑", "-").replace("–", "-")
    move = _MOVE.search(text)
    if not move:
        return baseline(case)

    no_reset = _NO_RESET.search(text)
    one_off = _ONE_OFF.search(text) or _UNCHANGED.search(text) or no_reset
    if not one_off:
        return baseline(case)

    # A negated reset is itself a preservation instruction.
    if _RESET.search(_NO_RESET.sub("", text)):
        return {"action": "clarify"}

    old, new = map(date.fromisoformat, (move["old"], move["new"]))
    # Generate the original schedule before applying exclusions and the final limit.
    # Removing the named move also prevents its dates from being treated as anchors.
    regular_request = text[:move.start()] + " " + text[move.end():]
    count = _COUNT.search(regular_request)
    regular_case = dict(case, request=_COUNT.sub("", regular_request))
    regular = baseline(regular_case)
    if regular["action"] != "list":
        return regular

    # The edited occurrence can begin outside the requested output window.
    source_day = baseline(dict(regular_case, window=[iso(old), iso(old)]))
    if iso(old) not in source_day.get("dates", ()):
        return {"action": "clarify"}

    dates = set(regular["dates"])
    dates.discard(iso(old))
    start, end = map(date.fromisoformat, case["window"])
    through = bound_date(text, "through|up to and including")
    before = bound_date(text, "stop before|end prior to")
    excluded = bound_date(text, "skip|omit")
    if (start <= new <= end and new != excluded
            and (through is None or new <= through)
            and (before is None or new < before)):
        dates.add(iso(new))
    ordered = sorted(dates)
    if count:
        ordered = ordered[:int(count[1])]
    return {"action": "list", "dates": ordered}
