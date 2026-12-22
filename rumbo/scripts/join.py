"""Join two copies of one decision record that changed on different computers.

join() is symmetric: both computers reach the same record whichever one joins first. It never
drops a row and never approves anything: where the two copies disagree about a status and their
last shared copy cannot settle it, the item becomes "uncertain".
"""
import hashlib
import json
import re

ROWS = ("items", "checks", "outcomes")
# Where a row names another row: (its kind, field) -> the kind of the row it names.
LINKS = {("items", "replaces"): "items", ("checks", "refs"): "items", ("checks", "replaces"): "checks",
         ("checks", "dropped_by"): "items", ("outcomes", "required_checks"): "checks"}
SOURCE_LINKS = ("source_ref", "target_ref", "policy_ref")
ABSENT = object()


class Unsettled(Exception):
    """Fields both copies changed in ways no rule can join; .lines names them."""

    def __init__(self, lines):
        super().__init__("; ".join(lines))
        self.lines = lines


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8", "surrogatepass")).hexdigest()


def _natural(row_id):
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.findall(r"\d+|\D+", row_id)]


def _by_id(record, kind):
    return {row["id"]: row for row in record.get(kind) or []}


def _three_way(ours, theirs, base):
    """The one value that carries every change since base, or ABSENT when both sides changed it."""
    if ours == theirs or theirs == base or (base is ABSENT and theirs is None):
        return ours
    return theirs if ours == base or (base is ABSENT and ours is None) else ABSENT


def _independent(kind, ours, theirs):
    """Whether two rows under one id were written separately, rather than one row edited twice."""
    if kind == "items":
        return " ".join(ours["quote"].split()) != " ".join(theirs["quote"].split())
    if kind == "checks":
        return (ours["kind"], ours.get("label")) != (theirs["kind"], theirs.get("label"))
    return ours["text"] != theirs["text"]


def _free_id(taken, row_id):
    match = re.fullmatch(r"(.*?)(\d+)", row_id)
    prefix = match.group(1) if match else row_id + "-"
    numbers = [int(found.group(1)) for other in taken
               for found in [re.fullmatch(re.escape(prefix) + r"(\d+)", other)] if found]
    return "%s%d" % (prefix, max(numbers, default=1) + 1)


def _renames(kind, ours, theirs, base):
    """New ids for one of each pair of separate rows that took the same id: ({ours}, {theirs})."""
    renamed = ({}, {})
    taken = set(ours) | set(theirs)
    for row_id in sorted(set(ours) & set(theirs) - set(base), key=_natural):
        here, there = ours[row_id], theirs[row_id]
        if here != there and _independent(kind, here, there):
            fresh = _free_id(taken, row_id)
            taken.add(fresh)
            renamed[digest(here) < digest(there)][row_id] = fresh
    return renamed


def _relabel(record, maps):
    """A copy of record with each kind's ids and every link to them renamed."""
    if not any(maps.values()):
        return record
    out = dict(record)
    for kind in ROWS:
        rows = []
        for row in record.get(kind) or []:
            row = dict(row, id=maps[kind].get(row["id"], row["id"]))
            for (owner, field), named in LINKS.items():
                value = row.get(field)
                if owner != kind or value is None:
                    continue
                row[field] = ([maps[named].get(ref, ref) for ref in value] if isinstance(value, list)
                              else maps[named].get(value, value))
            if row.get("source_check"):
                row["source_check"] = {key: maps["items"].get(value, value) if key in SOURCE_LINKS else value
                                       for key, value in row["source_check"].items()}
            rows.append(row)
        if record.get(kind) is not None:
            out[kind] = rows
    return out


def _join_links(ours, theirs, base):
    """Union of two lists of ids, without the ids either side took out since base."""
    ours, theirs, base = set(ours or ()), set(theirs or ()), set(base or ())
    return sorted((ours | theirs) - (base - ours) - (base - theirs), key=_natural)


def _join_item(ours, theirs, base, review):
    """One item both copies hold, or ABSENT when its wording changed on both."""
    joined = {}
    for field in dict.fromkeys(list(ours) + list(theirs)):
        here, there = ours.get(field), theirs.get(field)
        value = _three_way(here, there, base.get(field) if base else ABSENT)
        if value is ABSENT:
            if field == "status":
                value = "uncertain"
                review.append("%s: %s on one computer, %s on the other; now uncertain, so ask the user which stands"
                              % ((ours["id"],) + tuple(sorted((here, there)))))
            elif field == "replaces":
                value = _join_links(here, there, base and base.get(field))
            elif field == "ref":
                value = min(filter(None, (here, there)))
            else:
                return ABSENT
        if value is not None:
            joined[field] = value
    return joined


def _order(ours, theirs):
    if set(theirs) <= set(ours):
        return list(ours)
    if set(ours) <= set(theirs):
        return list(theirs)
    return sorted(set(ours) | set(theirs), key=_natural)


def _rivals(ours, theirs, base):
    """Items that each computer replaced with its own new item."""
    def replacers(rows):
        found = {}
        for row in rows.values():
            for ref in row.get("replaces") or []:
                found.setdefault(ref, set()).add(row["id"])
        return found

    here, there, before = replacers(ours), replacers(theirs), replacers(base)
    for ref in sorted(set(here) & set(there), key=_natural):
        only_here = here[ref] - there[ref] - before.get(ref, set())
        only_there = there[ref] - here[ref] - before.get(ref, set())
        if only_here and only_there:
            yield ref, sorted(only_here | only_there, key=_natural)


def join(ours, theirs, base=None, prefer=None):
    """(joined record, notes). base is the last copy both computers held, if known.

    notes holds "renamed" [(kind, side, old id, new id)] and "review" [lines for the user].
    prefer ("here" or "there") settles what no rule can; without it, Unsettled is raised.
    """
    base = base or {}
    maps = ({}, {})
    for kind in ROWS:
        for side, renamed in enumerate(_renames(kind, _by_id(ours, kind), _by_id(theirs, kind), _by_id(base, kind))):
            maps[side][kind] = renamed
    ours, theirs = _relabel(ours, maps[0]), _relabel(theirs, maps[1])
    review, unsettled = [], []

    def settle(name, here, there):
        if prefer:
            return here if prefer == "here" else there
        unsettled.append(name)
        return here

    joined = {}
    for field in dict.fromkeys(list(ours) + list(theirs)):
        if field in ROWS:
            continue
        here, there = ours.get(field), theirs.get(field)
        value = _three_way(here, there, base.get(field) if base else ABSENT)
        joined[field] = settle(field, here, there) if value is ABSENT else value
    for kind in ROWS:
        if ours.get(kind) is None and theirs.get(kind) is None:
            continue
        here, there, before = _by_id(ours, kind), _by_id(theirs, kind), _by_id(base, kind)
        rows = []
        for row_id in _order(here, there):
            if row_id not in here or row_id not in there:
                rows.append(here.get(row_id) or there[row_id])
                continue
            row = _three_way(here[row_id], there[row_id], before.get(row_id, ABSENT))
            if row is ABSENT and kind == "items":
                row = _join_item(here[row_id], there[row_id], before.get(row_id), review)
            rows.append(settle("%s %s" % (kind[:-1], row_id), here[row_id], there[row_id]) if row is ABSENT else row)
        joined[kind] = rows
    if unsettled:
        raise Unsettled(unsettled)
    for ref, rivals in _rivals(_by_id(ours, "items"), _by_id(theirs, "items"), _by_id(base, "items")):
        review.append("%s: replaced by %s, decided on different computers; ask the user which stands"
                      % (ref, " and ".join(rivals)))
    renamed = [(kind, side, old, new) for side, renames in zip(("here", "there"), maps)
               for kind in ROWS for old, new in renames[kind].items()]
    return joined, {"renamed": renamed, "review": review}
