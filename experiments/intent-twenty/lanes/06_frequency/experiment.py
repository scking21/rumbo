"""Exact civil-date recurrence retrieval. All inputs and outputs are in memory."""

import calendar
import random
import re
from datetime import date, timedelta


DAY = timedelta(days=1)
WEEKDAYS = tuple(calendar.day_name)
ISODATE = r"\d{4}-\d{2}-\d{2}"
TASKS = ("filter check", "ledger review", "seed inventory", "rehearsal", "stock count")
FAMILIES = (
    "fortnight", "four_weeks", "calendar_month", "month_end", "missing_monthday",
    "anchored_history", "missing_phase", "skip_once", "end_inclusive", "end_exclusive",
    "skip_then_count", "ordinal_weekday", "restart_phase", "workday_exception",
)


def iso(d):
    return d.isoformat()


def open_dates(dates):
    return {"action": "list", "dates": [iso(d) for d in dates]}


def choose(rng, *values):
    return rng.choice(values)


def make_case(seed):
    """Render prose from a planted recurrence; do not infer truth from emitted prose."""
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    start = date(rng.randrange(2021, 2035), rng.randint(1, 12), rng.randint(1, 23))
    end = start + timedelta(days=rng.randint(81, 118))
    anchor = start - timedelta(days=rng.randint(0, 19))
    step = choose(rng, 14, 28)
    rule = {"kind": "interval", "anchor": anchor, "step": step, "skip": None,
            "first_invalid": None, "maximum": None, "replacement": None}
    history = [{"type": "completed", "date": iso(start - timedelta(days=rng.randint(1, 15)))}]
    if family in ("anchored_history", "missing_phase", "fortnight"):
        step = 14
    if family == "four_weeks":
        step = 28
    rule["step"] = step
    weekday = WEEKDAYS[anchor.weekday()]
    if step == 14:
        cadence = choose(rng, "every two weeks", "fortnightly", f"every other {weekday}")
    else:
        cadence = choose(rng, "every four weeks", "every 28 days", "every fourth week")
    ref = choose(rng, f"starting on {iso(anchor)}", f"with a due date of {iso(anchor)}",
                 f"anchored on {iso(anchor)}")
    clauses = [cadence + ", " + ref]
    first_future = anchor
    while first_future < start:
        first_future += timedelta(days=step)
    boundary = first_future + timedelta(days=step * choose(rng, 1, 2))
    if family == "calendar_month":
        rule.update(kind="day", number=rng.randint(1, 28), clip=False)
        n = rule["number"]
        clauses = [choose(rng, f"monthly on day {n}", f"on day {n} of each month")]
    elif family == "month_end":
        rule["kind"] = "month_end"
        clauses = [choose(rng, "on the final calendar day of each month",
                           "on the last day of every month")]
    elif family == "missing_monthday":
        rule.update(kind="day", number=rng.choice([30, 31, 31]), clip=rng.choice([True, False]))
        clauses = [f'on day {rule["number"]} of each month']
        if rule["clip"]:
            clauses.append(choose(rng, "use month end in a shorter month",
                                  "use its final day when a month is too short"))
        else:
            clauses.append(choose(rng, "omit months without that date",
                                  "skip a month if that day does not exist"))
    elif family in ("anchored_history", "missing_phase"):
        clauses = [choose(rng, f"every other {weekday}", f"on alternating {weekday}s")]
        if family == "anchored_history":
            history.append({"type": "due", "date": iso(anchor)})
            rng.shuffle(history)
        else:
            rule["kind"] = "unknown"
    elif family == "skip_once":
        rule["skip"] = boundary
        clauses.append(choose(rng, f"skip {iso(boundary)}", f"omit {iso(boundary)}"))
        if rng.choice([True, False]):
            clauses.reverse()
    elif family in ("end_inclusive", "end_exclusive"):
        inclusive = family == "end_inclusive"
        rule["first_invalid"] = boundary + DAY if inclusive else boundary
        if inclusive:
            clauses.append(choose(rng, f"through {iso(boundary)} inclusive",
                                  f"include dates up to and including {iso(boundary)}"))
        else:
            clauses.append(choose(rng, f"stop before {iso(boundary)}", f"end prior to {iso(boundary)}"))
        if rng.choice([True, False]):
            clauses.reverse()
    elif family == "skip_then_count":
        rule["skip"] = first_future
        rule["maximum"] = choose(rng, 2, 3)
        clauses.extend([f"skip {iso(first_future)}",
                        f'list only the first {rule["maximum"]} remaining dates in this window'])
        rng.shuffle(clauses)
    elif family == "ordinal_weekday":
        n = choose(rng, 1, 2, 3, 4, -1)
        word = {1:"first", 2:"second", 3:"third", 4:"fourth", -1:"last"}[n]
        rule.update(kind="ordinal", ordinal=n, weekday=anchor.weekday())
        clauses = [f"on the {word} {weekday} of each month"]
    elif family == "restart_phase":
        new = boundary + timedelta(days=rng.randint(1, 4))
        rule["replacement"] = (boundary, new)
        clauses.append(choose(rng, f"move {iso(boundary)} to {iso(new)} and restart the cycle there",
                              f"reschedule {iso(boundary)} for {iso(new)} and count future intervals from there"))
    elif family == "workday_exception":
        rule.update(kind="workday", ordinal=choose(rng, 2, 3))
        word = {2:"second", 3:"third"}[rule["ordinal"]]
        clauses = [f"on the {word} to last working day of each month",
                   "working days are Monday to Friday, including holidays"]
    text = f'Due dates for the {rng.choice(TASKS)}: ' + "; ".join(clauses) + "."
    public = {"request": text, "window": [iso(start), iso(end)], "history": history}
    return family, public, rule


def calendar_oracle(window, rule):
    """Test each date against truth predicates. This does not parse instructions or step schedules."""
    if rule["kind"] == "unknown":
        return {"action":"clarify"}
    start, end = map(date.fromisoformat, window)
    results = []
    for offset in range((end-start).days + 1):
        d = start + timedelta(days=offset)
        if rule["first_invalid"] and d >= rule["first_invalid"]:
            break
        if d == rule["skip"]:
            continue
        last = calendar.monthrange(d.year, d.month)[1]
        kind = rule["kind"]
        if kind == "interval":
            phase = rule["anchor"]
            if rule["replacement"] and d >= rule["replacement"][0]:
                phase = rule["replacement"][1]
            elapsed = (d-phase).days
            due = elapsed >= 0 and elapsed % rule["step"] == 0
        elif kind == "day":
            due = d.day == (min(last, rule["number"]) if rule["clip"] else rule["number"])
        elif kind == "month_end":
            due = d.day == last
        elif kind == "ordinal":
            n = rule["ordinal"]
            due = d.weekday() == rule["weekday"] and (
                (d.day + 7 > last) if n == -1 else ((d.day - 1) // 7 + 1 == n))
        else:
            later_workdays = sum(date(d.year,d.month,i).weekday() < 5 for i in range(d.day+1,last+1))
            due = d.weekday() < 5 and later_workdays + 1 == rule["ordinal"]
        if due:
            results.append(d)
            if len(results) == rule["maximum"]:
                break
    return open_dates(results)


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


def predict(case, scoped):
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
    return predict(case,False)


def candidate(case):
    return predict(case,True)


def trial(seed):
    family,case,rule = make_case(seed)
    return {"case": case, "gold": calendar_oracle(case["window"],rule),
            "baseline": baseline(case), "candidate": candidate(case), "slice": family}
