"""Resolve a release request against a registry and an installation snapshot."""
import random
import re
from datetime import date, timedelta

VERSION = r"\d+\.\d+\.\d+"
DAY = r"\d{4}-\d{2}-\d{2}"
POLICY = ("Choose one version. Keep if all installed versions already match. With no eligible "
          "version report no match. An unspecified current minor requires clarification when "
          "multiple lines are deployed. A patch update may keep or advance every installation. Skip deprecated, future and runtime-incompatible releases. "
          "Use stable by default. Latest means highest version; last published means latest "
          "publication date, breaking ties by version. A span written [a,b) includes only its left endpoint.")
FAMILIES = ("numeric_control", "patch_line", "mixed_installations", "historical",
            "date_boundary", "symbolic_range", "prose_range", "rc_fallback",
            "negated_fallback", "historical_idiom")


def semver(label):
    core, _, preview = label.partition("-")
    components = tuple(int(v) for v in core.split("."))
    if not preview:
        return (*components, 2, 0)
    name, serial = preview.split(".")
    return (*components, {"beta": 0, "rc": 1}[name], int(serial))


def resolve(case, patch, bounds, rc_fallback, cutoff):
    """Run compiled constraints. A patch request targets the current minor without downgrading."""
    installed = [semver(v) for v in case["installed"]]
    lines = {v[:2] for v in installed}
    if patch and len(lines) != 1:
        return {"action": "clarify", "field": "current_minor"}
    pool = []
    for row in case["releases"]:
        tag, day, earliest, latest, deprecated = row
        if deprecated or day > case["today"] or not earliest <= case["runtime"] <= latest:
            continue
        version = semver(tag)
        if patch and (version[:2] not in lines or version < max(installed)):
            continue
        if any(not test(version, endpoint) for test, endpoint in bounds):
            continue
        if cutoff:
            boundary, inclusive = cutoff
            if day > boundary or (not inclusive and day == boundary):
                continue
        if version[3] == 2 or (rc_fallback and version[3] == 1):
            pool.append((version[3] == 2, day if cutoff else "", version, tag))
    if not pool:
        return {"action": "no_match"}
    chosen = max(pool)[-1]
    return {"action": "keep" if set(case["installed"]) == {chosen} else "select", "version": chosen}


def constraints(text, extended):
    import operator
    tests = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}
    pairs = re.findall(r"(>=|<=|>|<)\s*(" + VERSION + ")", text)
    if extended:
        interval = re.search(r"\[(" + VERSION + r"),\s*(" + VERSION + r")\)", text)
        if interval:
            pairs.extend(zip((">=", "<"), interval.groups()))
        patterns = ((">=", "at least|starting at"), ("<", "below|short of"),
                    ("<=", "at most|up to and including"), (">", "strictly above|newer than"))
        for op, wording in patterns:
            pairs.extend((op, n) for n in re.findall("(?:" + wording + r")\s+(" + VERSION + ")", text))
    return [(tests[op], semver(n)) for op, n in pairs]


def baseline(case):
    """Literal reader with version-aware filtering, standard comparisons and simple date grammar."""
    text = case["request"].lower()
    patch = any(t in text for t in ("current minor", "existing minor", "patch update"))
    cutoff = re.search(r"(before|by|through) (" + DAY + ")", text)
    boundary = (cutoff[2], cutoff[1] != "before") if cutoff else None
    rc = bool(re.search(r"(?:rc|release candidate)\b.*(?:if|fallback)|otherwise.*release candidate", text))
    return resolve(case, patch, constraints(text, False), rc, boundary)


def candidate(case):
    """Read scope, interval endpoints, preview exceptions and the requested ordering independently."""
    text = case["request"].lower()
    patch = any(t in text for t in ("current minor", "existing minor", "patch update",
                                     "first two components", "deployed minor", "same major.minor"))
    rc = bool(re.search(r"\brc\b|release candidate", text)) and any(
        t in text for t in ("if no", "unless", "otherwise", "only when", "failing that"))
    cutoff = None
    day = re.search(DAY, text)
    if day:
        exclusive = ("before", "strictly earlier", "on the prior side", "had yet to begin")
        inclusive = ("through", "by ", "no later than", "including uploads on")
        if any(t in text for t in exclusive):
            cutoff = (day[0], False)
        elif any(t in text for t in inclusive):
            cutoff = (day[0], True)
        else:
            return {"action": "clarify", "field": "date_boundary"}
    return resolve(case, patch, constraints(text, True), rc, cutoff)


def label(key):
    major, minor, patch, phase, serial = key
    return f"{major}.{minor}.{patch}" + ("" if phase == "stable" else f"-{phase}.{serial}")


def generate(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    major = rng.randint(1, 12)
    minor = rng.randint(2, 17)
    start = rng.choice([1, 2, 3, 5, 7])
    low, high = rng.choice([(8, 10), (9, 12), (9, 20), (8, 11)])
    now = date(2021, 1, 1) + timedelta(days=rng.randrange(3600))
    runtime = rng.randint(8, 22)
    records = []
    keys = [(major, minor, start), (major, minor, low), (major, minor, high),
            (major, minor, high+1), (major, minor+1, 0), (major, minor+1, 2),
            (major, minor+2, 0), (major+1, 0, 0), (major, minor-1, 21)]
    for index, core in enumerate(keys):
        supported = rng.random() < 0.74 or family == "numeric_control" and index <= 2
        a = runtime-rng.randint(0, 4) if supported else runtime+1
        b = runtime+rng.randint(1, 6)
        removed = rng.random() < 0.16
        days_ago = rng.randint(-4, 80)
        if family == "numeric_control" and index <= 3:
            removed, days_ago = index == 3, rng.randint(1, 60)
        if family == "numeric_control" and index == 0:
            days_ago = 80
        records.append(((*core, "stable", 0), days_ago, a, b, removed))
    for phase, serial in (("rc", 2), ("rc", 10), ("beta", rng.randint(3, 19))):
        records.append(((major, minor+1, 1, phase, serial), rng.randint(0, 40),
                        runtime-1, runtime+2, rng.random() < 0.14))
    installed = [(*keys[0], "stable", 0)]
    if family == "mixed_installations":
        installed.append((*rng.choice((keys[1], keys[4])), "stable", 0))
    elif family != "numeric_control" and rng.random() < 0.25:
        installed = [(*keys[2], "stable", 0)]
    records = [(k, max(0, age) if k in installed else age, a, b, retired)
               for k, age, a, b, retired in records]
    day_delta = rng.choice([row[1] for row in records if row[1] >= 0] or [0])
    boundary = (now-timedelta(days=day_delta)).isoformat()
    left = (major, minor+1, 0) if family in ("rc_fallback", "negated_fallback") else rng.choice(keys[:5])
    right = (major, minor+2, 0) if family in ("rc_fallback", "negated_fallback") else rng.choice(keys[4:8])
    lo, hi = ".".join(map(str, left)), ".".join(map(str, right))
    exact_right = family == "prose_range" and bool(rng.randrange(2))
    open_left = family == "prose_range" and bool(rng.randrange(2))
    if family == "numeric_control":
        request = "Latest compatible patch update on the existing minor, no previews."
    elif family in ("patch_line", "mixed_installations"):
        request = rng.choice(["Choose the latest patch update on our current minor, no previews.",
                              "Hold the first two components steady and choose the newest eligible stable patch.",
                              "Stick with the deployed minor and take the highest stable patch."])
    elif family == "historical":
        request = rng.choice([f"Which stable release was last published before {boundary}?",
                              f"Pick the last stable upload strictly earlier than {boundary}."])
    elif family == "date_boundary":
        request = rng.choice([f"Give the last stable release published through {boundary}.",
                              f"What was last published, including uploads on {boundary}?"])
    elif family == "historical_idiom":
        request = rng.choice([f"Which eligible upload came last while {boundary} had yet to begin?",
                              f"An upload on {boundary} already missed the boat. Which stable upload came last?"])
    elif family == "symbolic_range":
        request = rng.choice([f"Select the newest stable release >= {lo} and < {hi}.",
                              f"Which stable version is highest in [{lo}, {hi})?"])
    elif family == "prose_range":
        lower = rng.choice(["strictly above", "newer than"] if open_left else ["at least", "starting at"])
        upper = rng.choice(["at most", "up to and including"] if exact_right else ["below", "short of"])
        request = f"Pick the highest stable release {lower} {lo} and {upper} {hi}."
    elif family == "rc_fallback":
        request = f"Choose the latest release >= {lo} and < {hi}. Allow a release candidate only if no stable works."
    else:
        request = f"For [{lo}, {hi}), previews are out unless every stable fails. Failing that, take the newest RC."
    rng.shuffle(records)
    case = {"request": request, "policy": POLICY, "today": now.isoformat(), "runtime": runtime,
            "installed": [label(k) for k in installed],
            "columns": ["version", "published", "min_runtime", "max_runtime", "deprecated"],
            "releases": [[label(k), (now-timedelta(days=age)).isoformat(), a, b, retired]
                         for k, age, a, b, retired in records]}
    return case, (family, records, installed, runtime, day_delta, left, right, open_left, exact_right)


def oracle(family, records, installed, runtime, day_delta, left, right, open_left, exact_right):
    """Enumerate typed source facts, independently of text parsing, semver(), and resolve()."""
    patch = family in ("numeric_control", "patch_line", "mixed_installations")
    history = family in ("historical", "date_boundary", "historical_idiom")
    fallback = family in ("rc_fallback", "negated_fallback")
    if patch and len({k[:2] for k in installed}) > 1:
        return {"action": "clarify", "field": "current_minor"}
    eligible = []
    for k, age, minimum, maximum, deprecated in records:
        if age < 0 or deprecated or runtime not in range(minimum, maximum+1):
            continue
        core, phase = k[:3], k[3]
        if phase == "beta" or (phase == "rc" and not fallback):
            continue
        if patch and (core[:2] != installed[0][:2] or any(core < old[:3] for old in installed)):
            continue
        if history:
            if age < day_delta or (age == day_delta and family != "date_boundary"):
                continue
        elif not patch:
            # A prerelease on the endpoint core precedes that core's final release.
            position = (core, int(phase == "stable"))
            inside_left = position > (left, 1) if open_left else position >= (left, 1)
            inside_right = position <= (right, 1) if exact_right else position < (right, 1)
            if not (inside_left and inside_right):
                continue
        eligible.append((k, age))
    if not eligible:
        return {"action": "no_match"}
    if any(k[3] == "stable" for k, _ in eligible):
        eligible = [(k, age) for k, age in eligible if k[3] == "stable"]
    if history:
        last = min(age for _, age in eligible)
        eligible = [(k, age) for k, age in eligible if age == last]
    winner = max((k for k, _ in eligible), key=lambda k: (k[:3], k[4]))
    return {"action": "keep" if all(v == winner for v in installed) else "select",
            "version": label(winner)}


def trial(seed):
    case, details = generate(seed)
    return {"case": case, "gold": oracle(*details), "baseline": baseline(case),
            "candidate": candidate(case), "slice": details[0]}
