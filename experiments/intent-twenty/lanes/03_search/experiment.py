"""Identity retrieval over an in-memory inventory. No filesystem path lookup."""

import posixpath
import random
import re


def _has(text, phrase):
    return re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text, re.I) is not None


def _title_pool(case):
    query = case["query"]
    names = {row["name"].casefold() for row in case["artifacts"]}
    matches = {name for name in names if _has(query, name)}
    maximal = {name for name in matches if not any(name != other and name in other for other in matches)}
    return [row for row in case["artifacts"] if row["name"].casefold() in maximal], maximal


def _decide(rows, latest=False):
    if rows and latest:
        newest = max(row["modified"] for row in rows)
        rows = [row for row in rows if row["modified"] == newest]
    if len(rows) == 1:
        return {"action": "open", "id": rows[0]["id"]}
    return {"action": "clarify"}


# Titles and paths may both be quoted. Bare paths allow spaces up to the clause end.
_PATH = re.compile(r"""(["'`])((?:/|\.\.?/)[^"'\x60]+)\1|(?<![\w/"'\x60])((?:/|\.\.?/)[^,;?!\n"'\x60]+)""")
_RECENT = re.compile(r"\b(latest|newest|freshest|most recently (?:modified|edited|updated)|last (?:edited|modified|updated))\b", re.I)


def _paths(text, cwd):
    found = []
    for match in _PATH.finditer(text):
        raw = match[2] or re.split(r"\s+(?:and|but|even if|only if|please)\b", match[3], maxsplit=1, flags=re.I)[0].rstrip(" .")
        found.append(posixpath.normpath(posixpath.join(cwd, raw)).casefold())
    return found


def _at(row, path):
    folder = row["folder"].casefold()
    return path in (folder, posixpath.join(folder, row["name"].casefold()))


def _parts(row):
    return [part for part in row["folder"].casefold().split("/") if part]


def baseline(case):
    """Exact title/path, then unordered folder-term overlap and explicit recency."""
    rows, names = _title_pool(case)
    if len(names) != 1:
        return _decide([])
    query = case["query"].casefold()
    paths = _paths(query, case["cwd"])
    if paths:
        rows = [row for row in rows if all(_at(row, path) for path in paths)]
    elif rows:
        scores = [sum(_has(query, part) for part in set(_parts(row))) for row in rows]
        rows = [row for row, score in zip(rows, scores) if score == max(scores)]
    return _decide(rows, bool(_RECENT.search(query)))


def _ordered_pairs(text, components):
    # Visible components can appear in either parent/child or child/parent order.
    names = "|".join(re.escape(name) for name in sorted(components, key=lambda s: (-len(s), s)))
    if not names:
        return []
    a = r"(?<!\w)(" + names + r")(?!\w)"
    b = r"(?:the\s+)?(" + names + r")(?!\w)"
    links = []
    for match in re.finditer(a + r"(?:\s+(?:folder|directory))?\s+(?:under|inside|within|of)\s+" + b, text):
        links.append((match[2], match[1]))
    for match in re.finditer(a + r"(?:['’]s\s+|\s*(?:>|→)\s*|(?:\s+folder)?,?\s+then\s+)" + b, text):
        links.append((match[1], match[2]))
    return links


def _ordered(row, parent, child):
    parts = _parts(row)
    return any(part == parent and child in parts[index + 1:] for index, part in enumerate(parts))


def candidate(case):
    """Filter by location constraints before applying an optional temporal selector."""
    rows, names = _title_pool(case)
    if len(names) != 1:
        return _decide([])
    query = case["query"].casefold()
    # Incidental comparisons describe distractors, not selection criteria.
    query = re.split(r",?\s+(?:even (?:if|though)|regardless of|never mind)\b", query, maxsplit=1)[0]
    for path in _paths(query, case["cwd"]):
        rows = [row for row in rows if _at(row, path)]
    visible = _PATH.sub(" ", query)
    visible = re.sub(re.escape(next(iter(names))), " ", visible)
    if re.search(r"\b(?:right here|here|this (?:folder|directory)|current (?:folder|directory))\b", visible):
        rows = [row for row in rows if _at(row, case["cwd"].casefold())]
    if re.search(r"\b(?:parent (?:folder|directory)|one (?:folder|level) up)\b", visible):
        rows = [row for row in rows if _at(row, posixpath.dirname(case["cwd"]).casefold())]
    components = {part for row in case["artifacts"] for part in _parts(row)}
    mentioned = {part for part in components if _has(visible, part)}
    excluded = {
        part for part in mentioned
        if re.search(r"\b(?:outside(?: of)?|excluding|except(?: for)?|not(?: the one)?(?: in)?)\s+(?:the\s+)?" + re.escape(part) + r"(?!\w)", visible)
    }
    links = _ordered_pairs(visible, mentioned - excluded)
    for part in excluded:
        rows = [row for row in rows if part not in _parts(row)]
    for part in mentioned - excluded:
        rows = [row for row in rows if part in _parts(row)]
    for parent, child in links:
        rows = [row for row in rows if _ordered(row, parent, child)]
    return _decide(rows, bool(_RECENT.search(visible)))


_DEPARTMENTS = ("Finance", "Brand", "Community", "Operations", "Partnerships", "Design", "Product", "Member Support")
_STAGES = ("Review", "Launch", "Planning", "Archive", "Intake", "Handoff", "Field Work")
_TITLES = ("Decision memo", "Cost worksheet", "Launch brief", "Issue register", "Coverage map", "Planning notes", "Forecast", "Venue shortlist")
_FAMILIES = (
    "absolute", "relative", "folder_order", "place_before_recency", "scope_then_recency",
    "latest_overall", "tie", "bare_ambiguous", "leaf_ambiguous", "missing_folder",
    "exclusion", "deictic", "conflicting_paths", "shift_anchor", "shift_global_condition",
)


def generate(seed):
    """Realize an intent over a world with named roles. Labels depend on roles and timestamps."""
    rng = random.Random(seed)
    family = rng.choice(_FAMILIES)
    root = "/" + rng.choice(("Studio", "Work", "Shared", "Portfolio", "Team Space"))
    dept, other_dept = rng.sample(_DEPARTMENTS, 2)
    stage, other_stage = rng.sample(_STAGES, 2)
    title, other_title = rng.sample(_TITLES, 2)
    path = posixpath.join
    # A reversed branch is a true duplicate for bag-of-folder-terms ranking.
    folders = [path(root, dept, stage), path(root, other_dept, stage), path(root, dept, other_stage),
               path(root, stage, dept), path(root, other_dept, other_stage)]
    branches = list(range(len(folders)))
    focus, peer, sibling, reverse, diagonal = branches
    ids = rng.sample(range(100000, 999999), 8)
    times = rng.sample(range(100, 2400), 8)
    if family == "place_before_recency":
        times[peer], times[focus] = max(times) + 1, min(times) - 1
    if family == "tie":
        times[peer] = times[focus] = max(times) + 1
    if family == "scope_then_recency":
        times[diagonal] = max(times) + 1
    rows = [{"id": "doc-" + str(ids[i]), "folder": folder, "name": title, "modified": times[i]}
            for i, folder in enumerate(folders)]
    # A differently named row in the target folder competes for recency; an additional
    # same-prefix title elsewhere tests whether exact titles outrank substring matches.
    rows.extend([
        {"id": "doc-" + str(ids[5]), "folder": folders[focus], "name": other_title, "modified": times[5]},
        {"id": "doc-" + str(ids[6]), "folder": folders[rng.choice(branches)], "name": title + " appendix", "modified": max(times) + 5},
    ])
    cwd = rng.choice((folders[peer], folders[sibling], folders[diagonal], path(folders[diagonal], "Incoming")))
    display = rng.choice((title, '"' + title + '"', "'" + title + "'"))
    ask = rng.choice(("Open", "Bring up", "Find", "Show me"))
    clause = f"{ask} {display}"
    dest = folders[focus]
    expected = focus
    if family == "absolute":
        query = rng.choice((f'{clause} from "{dest}".', f'{ask} "{path(dest, title)}".'))
    elif family == "relative":
        relative = posixpath.relpath(dest, cwd)
        query = rng.choice((f'{clause} in "{relative}".', f'{ask} "{path(relative, title)}".'))
    elif family == "folder_order":
        query = rng.choice((f"{clause} from the {stage} folder under {dept}.",
                            f"{clause} in {dept}’s {stage} folder.", f"{clause} in {dept}, then {stage}."))
    elif family == "place_before_recency":
        query = rng.choice((f"{clause} in {dept}'s {stage} folder, even if a different copy is the latest.",
                            f"{clause} from {stage} under {dept}, regardless of which copy was last edited."))
    elif family == "scope_then_recency":
        query = f"{ask} the {rng.choice(('newest', 'most recently updated'))} {display} under {dept}."
        expected = max((focus, sibling, reverse), key=times.__getitem__)
    elif family in ("latest_overall", "tie"):
        query = f"{ask} the {rng.choice(('latest', 'newest', 'most recently modified'))} {display} across all folders."
        expected = None if family == "tie" else max(branches, key=times.__getitem__)
    elif family == "bare_ambiguous":
        query, expected = f"{clause}, please.", None
    elif family == "leaf_ambiguous":
        query, expected = f"{clause} somewhere in {stage}.", None
    elif family == "missing_folder":
        query, expected = f'{clause} in "{path(root, dept, "Unsorted")}".', None
    elif family == "exclusion":
        query = f"{clause} in {other_stage}, {rng.choice(('outside', 'excluding', 'not in'))} {other_dept}."
        expected = sibling
    elif family == "deictic":
        index = rng.choice(branches)
        cwd = rng.choice((folders[index], path(folders[index], "Incoming")))
        phrase = "here" if cwd == folders[index] else rng.choice(("in the parent folder", "one level up"))
        query, expected = f"{clause} {phrase}.", index
    elif family == "conflicting_paths":
        query, expected = f'{clause} only if it is in both "{dest}" and "{folders[peer]}".', None
    elif family == "shift_anchor":
        query = f'{clause} from the same folder as "{other_title}".'
    else:
        query = f'{clause} in "{dest}" only if it is the newest copy overall.'
        expected = focus if times[focus] == max(times[i] for i in branches) else None
    gold = {"action": "clarify"} if expected is None else {"action": "open", "id": rows[expected]["id"]}
    rng.shuffle(rows)
    return {"query": query, "cwd": cwd, "artifacts": rows}, gold, family


def trial(seed: int) -> dict:
    case, gold, family = generate(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case), "candidate": candidate(case), "slice": family}
