"""Resolve a possibly mistranscribed label-printer model against a local catalog."""

import random
import re


RULES = (
    "Find the unique catalog model and revision that fit the customer's report. "
    "Hand-read codes allow one inserted, dropped, replaced, or adjacent-swapped "
    "character. Scanner readings are exact. With alternate readings, either "
    "may be correct. Ignore separators and case in model codes. Treat other "
    "reported features as reliable. Ask for clarification if zero or multiple rows fit."
)
FAMILIES = (
    "verified", "exact_decoy", "short_copy", "transposed", "check_mark",
    "ambiguous_copy", "revision", "two_readings", "joint_features",
    "conflicting_report", "unseen_wording", "unlisted_verified",
)
PORTS = ("USB", "Ethernet", "Wi-Fi")
ROLLER_WIDTHS = (24, 36, 48, 62)


def decision(rows):
    if len(rows) != 1:
        return {"action": "clarify"}
    return {"action": "identify", "model": rows[0]["model"], "revision": rows[0]["revision"]}


def inventory(rng):
    letters = rng.choice(("VX", "LT", "XR", "LP", "NR", "TK", "RS", "WM"))
    digits = rng.sample("0123456789", 5)
    model = "".join(digits)
    other_digit = rng.choice(sorted(set("0123456789") - set(digits)))
    models = [
        model, model[:2] + other_digit + model[3:], model,
        model[1] + model[0] + model[2:], model[:-1],
        model[:1] + other_digit + model[1:], model[1:] + other_digit,
    ]
    ports = rng.sample(PORTS, 3)
    widths = rng.sample(ROLLER_WIDTHS, 4)
    revisions = rng.sample("ABCD", 3)
    seals = rng.sample(range(10, 99), 5)
    shapes = [
        (0, 0, 0, 0), (1, 1, 0, 1), (0, 0, 1, 2), (2, 1, 1, 3),
        (0, 2, 2, 1), (1, 0, 2, 3), (2, 3, 0, 4),
    ]
    rows = []
    for code, (p, w, r, s) in zip(models, shapes):
        rows.append({"model": letters + "-" + code, "port": ports[p],
                     "width_mm": widths[w], "revision": revisions[r], "seal": seals[s]})
    return rows


def show_model(rng, model):
    rendered = model.replace("-", rng.choice(("-", "-", " ", "")))
    return rendered.lower() if rng.random() < .23 else rendered


def feature_text(rng, key, value, shifted):
    if key == "port":
        usual = {
            "USB": ("connects by USB", "uses the USB port", "has a universal serial bus connector"),
            "Ethernet": ("has Ethernet", "uses a wired network jack", "plugs into an RJ45 socket"),
            "Wi-Fi": ("connects by Wi-Fi", "uses wireless LAN", "joins the wireless network"),
        }
        unusual = {
            "USB": ("connects using the square printer cable", "has the type-B data socket"),
            "Ethernet": ("takes a patch lead to the switch", "connects via 802.3"),
            "Wi-Fi": ("joins the shop's SSID", "has an 802.11 radio"),
        }
        return rng.choice((unusual if shifted else usual)[value])
    if key == "width_mm":
        return rng.choice((f"takes {value} mm rolls", f"uses {value}-millimetre stock",
                           f"has {value}mm media"))
    if key == "seal":
        return rng.choice((f"has inspection stamp {value}", f"bears seal number {value}",
                           f"shows {value} on the QC dot"))
    return rng.choice((f"is revision {value}", f"has rev. {value} on the plate",
                       f"carries the series-{value} revision tag"))


def build_case(seed):
    rng = random.Random(seed)
    family = FAMILIES[seed % len(FAMILIES)]
    rows = inventory(rng)
    source = rng.choice(rows)
    verified = family in ("verified", "revision", "unlisted_verified")
    reads = [source["model"]]
    clues = []
    if family in ("exact_decoy", "unseen_wording"):
        source = rows[1]
        copied = rng.choice(rows[:2]) if family == "unseen_wording" else rows[0]
        reads = [copied["model"]]
        clues = [("port", source["port"]), ("revision", source["revision"])]
    elif family == "short_copy":
        code = source["model"]
        pos = rng.randrange(3, len(code))
        reads = [code[:pos] + code[pos + 1:]]
        clues = [(key, source[key]) for key in rng.sample(("port", "width_mm", "seal"), 2)]
    elif family == "transposed":
        code = source["model"]
        pos = rng.randrange(3, len(code) - 1)
        reads = [code[:pos] + code[pos + 1] + code[pos] + code[pos + 2:]]
        clues = [("seal", source["seal"])]
    elif family == "check_mark":
        source = rng.choice((rows[0], rows[1], rows[2]))
        reads = [rows[0]["model"]]
        clues = [("seal", source["seal"]), ("width_mm", source["width_mm"])]
    elif family == "ambiguous_copy":
        reads = [rng.choice((rows[0], rows[1], rows[3], rows[4]))["model"]]
    elif family == "revision":
        source = rng.choice((rows[0], rows[2]))
        reads = [source["model"]]
        clues = [("revision", source["revision"])]
    elif family == "two_readings":
        alternate = rng.choice([row for row in rows if row["model"] != source["model"]])
        reads.append(alternate["model"])
        rng.shuffle(reads)
        keys = rng.sample(("port", "width_mm", "revision", "seal"), rng.randrange(3))
        clues = [(key, source[key]) for key in keys]
    elif family == "joint_features":
        source = rng.choice((rows[1], rows[3], rows[4], rows[5]))
        reads = [rows[0]["model"]]
        clues = [("port", source["port"]), ("width_mm", source["width_mm"])]
    elif family == "conflicting_report":
        available_seals = {row["seal"] for row in rows}
        absent_seal = rng.choice([i for i in range(10, 99) if i not in available_seals])
        clues = [("seal", absent_seal), ("port", source["port"])]
    elif family == "unlisted_verified":
        reads = [source["model"] + rng.choice("0123456789")]
    if verified:
        start = rng.choice(("The scanner returned", "The barcode scanner says", "I scanned"))
    else:
        start = rng.choice(("I copied the plate as", "I think the faded model reads",
                             "My handwritten note says", "I made out"))
    codes = " or ".join(show_model(rng, reading) for reading in reads)
    details = [feature_text(rng, k, v, family == "unseen_wording") for k, v in clues]
    rng.shuffle(details)
    report = start + " " + codes + "."
    if details:
        report += " " + rng.choice(("The machine ", "My printer ", "The unit ")) + " and ".join(details) + "."
    report += " " + rng.choice(("Which catalog entry is mine?", "Can you identify it?", "Which one is it?"))
    rows = list(rows)
    rng.shuffle(rows)
    case = {"intake": RULES, "catalog": rows, "request": report}
    return case, (verified, reads, clues), family


def could_emit(canonical, reading, scanned):
    """Oracle: generate one local transcription operation from the source spelling."""
    a = canonical.replace("-", "")
    b = reading.replace("-", "")
    if a == b:
        return True
    if scanned:
        return False
    if len(a) == len(b):
        if any(a[:i] + b[i] + a[i + 1:] == b for i in range(len(a))):
            return True
        return any(a[:i] + a[i:i + 2][::-1] + a[i + 2:] == b for i in range(len(a) - 1))
    long, short = (a, b) if len(a) > len(b) else (b, a)
    return any(long[:i] + long[i + 1:] == short for i in range(len(long)))


def answer_key(rows, report):
    scanned, readings, clues = report
    admissible = [row for row in rows if all(row[k] == v for k, v in clues)
                  and any(could_emit(row["model"], r, scanned) for r in readings)]
    return decision(admissible)


def distance(left, right):
    """Optimal-string-alignment distance, including adjacent transpositions."""
    if left == right:
        return 0
    previous = list(range(len(right) + 1))
    before_previous = previous
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            best = min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (a != b))
            if i > 1 and j > 1 and a == right[j - 2] and left[i - 2] == b:
                best = min(best, before_previous[j - 2] + 1)
            current.append(best)
        before_previous, previous = previous, current
    return previous[-1]


def public_evidence(case):
    text = case["request"].lower()
    readings = [a + b for a, b in re.findall(r"\b([a-z]{2})[- ]?(\d{3,7})\b", text)]
    scanned = bool(re.search(r"\b(?:scanned|scanner)\b", text))
    values = {}
    port_terms = (("USB", r"\busb\b|universal serial bus"),
                  ("Wi-Fi", r"wi[- ]?fi|wireless"),
                  ("Ethernet", r"ethernet|wired network|rj[- ]?45"))
    for port, pattern in port_terms:
        if re.search(pattern, text):
            values["port"] = port
            break
    patterns = (
        ("width_mm", r"(\d+)\s*[- ]?\s*(?:mm|millimetre)"),
        ("seal", r"(?:stamp|seal number)\s+(\d+)|(\d+) on the qc dot"),
        ("revision", r"(?:revision |rev\.\s*|series-)([a-d])\b"),
    )
    for key, pattern in patterns:
        match = re.search(pattern, text)
        if match:
            value = next(group for group in match.groups() if group is not None)
            values[key] = value.upper() if key == "revision" else int(value)
    return readings, scanned, values


def scored_rows(case):
    readings, scanned, clues = public_evidence(case)
    distances = {}
    for row in case["catalog"]:
        code = re.sub(r"[^a-z0-9]", "", row["model"].lower())
        if code not in distances:
            distances[code] = min((distance(code, reading) for reading in readings), default=99)
        gap = distances[code]
        if gap <= int(not scanned):
            disagreements = sum(row[key] != value for key, value in clues.items())
            yield row, gap, disagreements


def baseline(case):
    """Among rows fitting the reported features, take a unique closest spelling."""
    compatible = [(row, gap) for row, gap, conflicts in scored_rows(case) if conflicts == 0]
    best = min((gap for _, gap in compatible), default=None)
    return decision([row for row, gap in compatible if gap == best])


def candidate(case):
    """Every reported feature is a constraint across the full noise budget."""
    return decision([row for row, _, conflicts in scored_rows(case) if conflicts == 0])


def trial(seed):
    case, report, family = build_case(seed)
    return {"case": case, "gold": answer_key(case["catalog"], report),
            "baseline": baseline(case), "candidate": candidate(case), "slice": family}
