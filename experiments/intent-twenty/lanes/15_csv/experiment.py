"""Measure the table actually received by a text-only delimited-file importer."""
import csv
import io
import random
import re


def serialize(rows, delimiter):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=delimiter, lineterminator="\r\n")
    writer.writerows(rows)
    return stream.getvalue()


def parse(payload, delimiter):
    return list(csv.reader(io.StringIO(payload, newline=""), delimiter=delimiter, strict=True))


def mentioned(text, headers):
    return [label for label in re.findall(r"`([^`]+)`", text) if label in headers]


def place(headers, moving, anchor, after):
    remainder = [name for name in headers if name != moving]
    index = remainder.index(anchor) + int(after)
    return remainder[:index] + [moving] + remainder[index:]


def common_order(text, headers):
    """Conventional order lists, omission, moving a field and source-order copies."""
    fields = mentioned(text, headers)
    lower = text.lower()
    if not fields:
        return list(headers)
    if "omit " in lower or "except " in lower:
        return [field for field in headers if field not in fields]
    if len(fields) == 2 and "move " in lower:
        if " before " in lower or " after " in lower:
            return place(headers, *fields, after=" after " in lower)
    if len(fields) == 2 and lower.startswith("swap "):
        a, b = fields
        return [b if h == a else a if h == b else h for h in headers]
    if len(fields) == 1:
        rest = [field for field in headers if field not in fields]
        if re.search(r"\bfirst\b", lower):
            return fields + rest
        if re.search(r"\blast\b", lower):
            return rest + fields
    return list(dict.fromkeys(fields))


def interpret_order(text, headers):
    # A later correction supersedes the earlier layout.
    current = re.split(r"(?:actually[, ]+|instead[, ]+|final layout\s*[:=]|scratch that[, ]+)",
                       text, flags=re.I)[-1].strip()
    lower = current.lower()
    fields = mentioned(current, headers)
    if "standard order" in lower or "usual order" in lower:
        return None
    if "right to left" in lower or "last to first" in lower:
        return list(reversed(fields))
    if len(fields) == 2 and "rest" in lower:
        if "immediately precede" in lower:
            return place(headers, *fields, after=False)
        if "immediately follow" in lower or "just behind" in lower:
            return place(headers, *fields, after=True)
        if any(term in lower for term in ("swap", "exchange", "trade the positions")):
            a, b = fields
            return [b if h == a else a if h == b else h for h in headers]
    if len(fields) == 1 and ("rest" in lower or "other" in lower):
        rest = [h for h in headers if h != fields[0]]
        if re.search(r"\b(last|far right|end)\b", lower):
            return rest + fields
        if re.search(r"\b(first|far left|start)\b", lower):
            return fields + rest
    return common_order(current, headers)


def value_rule(text, headers, advanced):
    """Return (field, exact marker), a no-op, or an under-specified rule."""
    lower = text.lower()
    fields = mentioned(text, headers)
    quoted = re.findall(r'"([^"]+)"', text)
    if any(phrase in lower for phrase in ("replace exactly", "clear the exact", "reads exactly")):
        if len(fields) == len(quoted) == 1:
            return (fields[0], quoted[0])
        return None
    if "tidy" in lower or "clean up" in lower:
        return None
    if advanced and any(phrase in lower for phrase in ("leave the cell empty", "send a blank")):
        if len(fields) == len(quoted) == 1:
            return (fields[0], quoted[0])
        return None
    return (None, None)


def convert(case, advanced):
    layout, _, values = case["request"].partition("\n")
    rows = parse(case["source"]["payload"], case["source"]["delimiter"])
    headers = rows[0]
    order = interpret_order(layout, headers) if advanced else common_order(layout, headers)
    if not advanced and ("usual order" in layout.lower() or "standard order" in layout.lower()):
        order = None
    rule = value_rule(values, headers, advanced)
    issues = []
    if order is None:
        issues.append("column_order")
    if rule is None:
        touched = mentioned(values, headers)
        if advanced and order is not None and touched and not set(touched).intersection(order):
            rule = (None, None)
        else:
            issues.append("missing_value_rule")
    if issues:
        return {"action": "clarify", "fields": issues}
    field, marker = rule
    indexes = [headers.index(label) for label in order]
    target = [order]
    for record in rows[1:]:
        target.append(["" if headers[i] == field and record[i] == marker else record[i] for i in indexes])
    return {"action": "export", "payload": serialize(target, case["importer"]["delimiter"])}


def baseline(case):
    return convert(case, advanced=False)


def candidate(case):
    return convert(case, advanced=True)


def received(action, importer):
    if action["action"] != "export":
        return action
    try:
        rows = parse(action["payload"], importer["delimiter"])
    except csv.Error:
        return {"action": "invalid"}
    if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
        return {"action": "invalid"}
    return {"action": "export", "rows": rows}


SCHEMAS = [
    ("Member ID", "Depot", "Status", "Memo", "Batch"),
    ("Vendor code", "Territory", "Flag", "Comment", "Lot"),
    ("Parcel ID", "Office", "Review", "Free text", "Run"),
]
MARKERS = ["N/A", "NA", "NULL", "none", "—", "?"]
NOTES = ['Use "main" desk', "dock 2, gate 4", "before;after", "blue\tgreen",
         "floor 1\r\nfloor 2", "  hold  ", "rear | west", 'Mon, "PM"\nslot', "café", "修理"]


def layout_case(rng, headers, kind):
    def ref(name):
        return f"`{name}`"

    a, b = rng.sample(headers, 2)
    subset = rng.sample(headers, rng.randint(2, len(headers)))
    labels = ", ".join(map(ref, subset))
    remaining = [h for h in headers if h != a]
    if kind == "copy":
        return rng.choice(["Use the feed's column order.", "Carry over every column in source order."]), headers
    if kind == "projection":
        return rng.choice([f"Export these columns in order: {labels}.", f"For import I need only {labels}, in that sequence."]), subset
    if kind == "omit":
        return rng.choice([f"Omit {ref(a)} and keep source order.", f"Import everything except {ref(a)}."]), remaining
    if kind == "move":
        after = rng.choice([False, True])
        insert = remaining.index(b) + int(after)
        expected = remaining[:insert] + [a] + remaining[insert:]
        return f"Move {ref(a)} {'after' if after else 'before'} {ref(b)} and keep the other columns.", expected
    if kind == "bookend":
        first = rng.choice([False, True])
        edge = rng.choice(["first", "at the far left"]) if first else rng.choice(["last", "at the far right"])
        return f"Put {ref(a)} {edge}, keeping the rest in feed order.", ([a] + remaining if first else remaining + [a])
    if kind == "correction":
        old = rng.sample(headers, rng.randint(2, len(headers)))
        correction = rng.choice(["Actually, use", "Scratch that, use", "Instead, use"])
        return f"The draft called for {', '.join(map(ref, old))}. {correction} {labels}.", subset
    if kind == "reverse_list":
        return rng.choice([f"Reading right to left, I should see {labels}.", f"From last to first, the required fields are {labels}."]), subset[::-1]
    if kind == "relative":
        after = rng.choice([False, True])
        relation = rng.choice(["immediately follow", "sit just behind"]) if after else "immediately precede"
        insert = remaining.index(b) + int(after)
        return f"Let {ref(a)} {relation} {ref(b)}. Keep the rest in feed order.", remaining[:insert] + [a] + remaining[insert:]
    if kind == "subrange":
        start, end = sorted((headers.index(a), headers.index(b)))
        left, right = ref(headers[start]), ref(headers[end])
        instruction = rng.choice([
            f"Keep the source layout, but read the run from {left} through {right} right to left, inclusive.",
            f"Between {left} and {right}, reverse the columns including both endpoints. Keep everything outside as supplied.",
        ])
        return instruction, headers[:start] + headers[start:end + 1][::-1] + headers[end + 1:]
    if kind == "swap":
        verb = rng.choice(["Swap", "Exchange", "Trade the positions of"])
        expected = headers[:]
        i, j = headers.index(a), headers.index(b)
        expected[i], expected[j] = expected[j], expected[i]
        return f"{verb} {ref(a)} and {ref(b)}, leaving the rest in place.", expected
    return rng.choice(["Use the import team's standard order.", "Please use our usual order."]), None


def make_trial(seed):
    rng = random.Random(seed)
    identifier, place_name, flag, note, batch = rng.choice(SCHEMAS)
    headers = [identifier, place_name, flag, note, batch]
    rng.shuffle(headers)
    src, dst = rng.choice([(",", ";"), ("\t", ","), ("|", ","), (";", "\t"), (",", ","), ("|", ";")])
    marker = rng.choice(MARKERS)
    # Include an exact marker, a near miss, an actual blank and the same marker in
    # another field. Their positions vary. Counts and row values vary independently.
    flags = [marker, "", marker + " ", rng.choice(["OK", "pending"])]
    flags += [rng.choice(MARKERS + ["", "OK"]) for _ in range(rng.randrange(3))]
    rng.shuffle(flags)
    records = []
    for index, status in enumerate(flags):
        code = str(rng.randrange(1, 10000)).zfill(rng.randrange(5, 9))
        values = {identifier: code, place_name: rng.choice(["North", "Quai;3", "A|B", "San José", "A,2"]),
                  flag: status, note: marker if index == 0 else rng.choice(NOTES), batch: f"{rng.randrange(99):03}"}
        records.append(values)
    kind = rng.choice(["projection", "projection", "copy", "omit", "move", "bookend", "correction",
                       "reverse_list", "relative", "swap", "subrange", "unknown_layout"])
    layout_text, order = layout_case(rng, headers, kind)
    mode = rng.choice(["verbatim", "verbatim", "explicit", "conditional", "unknown"])
    if mode == "verbatim":
        values_text = rng.choice(["Keep the cells verbatim, including blanks.", "All values are text. Copy the spelling and padding.",
                                  f'A literal "{marker}" stays literal, including in `{flag}`.'])
    elif mode == "explicit":
        values_text = f'In `{flag}`, replace exactly "{marker}" with an empty cell.'
    elif mode == "conditional":
        values_text = rng.choice([f'If `{flag}` reads exactly "{marker}", send a blank in its place.',
                                  f'For "{marker}" alone in `{flag}`, leave the cell empty.'])
    else:
        values_text = rng.choice([f"Clean up missing-value labels in `{flag}`.", f"Tidy any missing-looking labels in `{flag}`."])
    public = {"request": layout_text + "\n" + values_text,
              "source": {"delimiter": src, "payload": serialize([headers] + [[r[h] for h in headers] for r in records], src)},
              "importer": {"delimiter": dst, "schema": "all fields text, header required, no automatic NA tokens",
                           "defaults": "Keep original cell contents. Ask for any requested but unspecified layout or missing-value convention."}}
    issues = [key for key, missing in (("column_order", order is None), ("missing_value_rule", mode == "unknown" and (order is None or flag in order))) if missing]
    if issues:
        gold = {"action": "clarify", "fields": issues}
    else:
        gold_rows = [order]
        for record in records:
            shaped = dict(record)
            if mode in ("explicit", "conditional") and shaped[flag] == marker:
                shaped[flag] = ""
            gold_rows.append([shaped[h] for h in order])
        gold = {"action": "export", "rows": gold_rows}
    return public, gold, kind + "/" + mode


def trial(seed):
    case, gold, family = make_trial(seed)
    return {"case": case, "gold": gold, "baseline": received(baseline(case), case["importer"]),
            "candidate": received(candidate(case), case["importer"]), "slice": family}
