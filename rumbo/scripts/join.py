"""Join two copies of one decision record that changed on different computers.

Nothing is inferred from what the rows say. Every row keeps the name it was born with, and every
value the name of the edit that wrote it, so a copy knows which edits it has seen. When one copy has
seen the edit behind the other's value and holds another value, it changed that value later and
wins. When neither has seen the other's edit, both changed it, and a rule or the user settles it.

A history is {"edits": set of edit names, "rows": {kind: {id: {"born": set of names, value: edit}}}}.
An edit name is a digest of what the edit led to, so two clones making the same change make one edit.
"""
import hashlib
import json
import re

ROWS = ("items", "checks", "outcomes")
# Where a row names another row: (its kind, field) -> the kind of the row it names.
LINKS = {("items", "replaces"): "items", ("checks", "refs"): "items", ("checks", "replaces"): "checks",
         ("checks", "dropped_by"): "items", ("outcomes", "required_checks"): "checks"}
SOURCE_LINKS = ("source_ref", "target_ref", "policy_ref")
# The fields of a row that change on their own. "words" is all the rest: it changes as one.
APART = {"items": ("id", "status", "replaces", "ref"), "checks": ("id", "replaces", "dropped_by"), "outcomes": ("id",)}
TOP = "record"  # the kind of the one row that holds the record's own fields
LINK = "\0"
NEW = object()
EDIT_NAME = re.compile(r"[0-9a-f]{10}")


class Unsettled(Exception):
    """Values both copies changed in ways no rule can join; .lines names them."""

    def __init__(self, lines):
        super().__init__("; ".join(lines))
        self.lines = lines


def digest(value):
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def natural(row_id):
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.findall(r"[0-9]+|[^0-9]+", row_id)]


def free_id(taken, row_id):
    match = re.fullmatch(r"(.*?)([0-9]+)", row_id, re.DOTALL)
    prefix = match.group(1) if match else row_id + "-"
    numbers = [int(found.group(1)) for other in taken
               for found in [re.fullmatch(re.escape(prefix) + r"([0-9]+)", other)] if found]
    return "%s%d" % (prefix, max(numbers, default=1) + 1)


def _rows(record):
    """{kind: {id: row}}, the record's own fields as one more row."""
    rows = {kind: {row["id"]: row for row in record.get(kind) or []} for kind in ROWS}
    rows[TOP] = {TOP: {field: value for field, value in record.items() if field not in ROWS}}
    return rows


def _values(kind, row):
    """{name: value} of the parts of a row that change on their own."""
    if kind == TOP:
        return row
    values = {field: row.get(field) for field in APART[kind]}
    values["words"] = {field: value for field, value in row.items() if field not in APART[kind]}
    return values


def _row(kind, values, like):
    """The row that holds values, its fields in the order of the row like."""
    words = values if kind == TOP else values["words"]
    row = dict({} if kind == TOP else {field: values[field] for field in APART[kind]}, **words)
    return {field: row[field] for field in dict.fromkeys([*like, *row])
            if field in row and (row[field] is not None or like.get(field, row) is None)}


def _relink(kind, row, to):
    """row with to(kind, id) in place of every id of another row."""
    row = dict(row)
    for (owner, field), named in LINKS.items():
        value = row.get(field)
        if owner == kind and value is not None:
            row[field] = [to(named, ref) for ref in value] if isinstance(value, list) else to(named, value)
    if kind == "outcomes" and row.get("source_check"):
        row["source_check"] = {key: to("items", value) if key in SOURCE_LINKS else value
                               for key, value in row["source_check"].items()}
    if kind == "items" and isinstance(row.get("scope"), str):
        row["scope"] = to("outcomes", row["scope"])  # what is said about one outcome has its id as scope
    return row


# ------------------------------------------------------------ history


def grown(record, before=None, history=None):
    """The history of record, which changed on this computer since it was before with that history."""
    history = history or {"edits": set(), "rows": {}}
    old, now, fresh = _rows(before or {}), _rows(record), False
    rows = {}
    for kind in now:
        rows[kind] = {}
        for row_id, row in now[kind].items():
            marks = history["rows"].get(kind, {}).get(row_id)
            if marks is None:
                marks, was = {"born": {NEW}}, {}
                fresh = True
            else:
                was = _values(kind, old[kind][row_id])
            values = _values(kind, row)
            changed = [name for name in dict.fromkeys([*values, *was]) if name not in marks
                       or values.get(name) != was.get(name)]
            fresh = fresh or bool(changed)
            rows[kind][row_id] = dict(marks, **{name: NEW for name in changed})
    return _name_edit(rows, history["edits"], record) if fresh else {"edits": set(history["edits"]), "rows": rows}


def _name_edit(rows, edits, record):
    """The history in which everything marked NEW was written by one edit, named after what it led to."""
    edit = digest([sorted(edits), {kind: sorted(of_kind.items()) for kind, of_kind in _rows(record).items()}])[:10]
    return {"edits": set(edits) | {edit}, "rows": {kind: {row_id: {
        name: ({"%s:%s" % (edit, row_id) if uid is NEW else uid for uid in mark} if name == "born"
               else edit if mark is NEW else mark) for name, mark in marks.items()}
        for row_id, marks in of_kind.items()} for kind, of_kind in rows.items()}}


def encode(history, record):
    """The history of record as short JSON: edits by their place in the list, and no entry for a row whose every
    value is from the first edit, which wrote the most."""
    uses = {edit: 0 for edit in history["edits"]}
    for of_kind in history["rows"].values():
        for marks in of_kind.values():
            for name, mark in marks.items():
                if name != "born":
                    uses[mark] = uses.get(mark, 0) + 1
    edits = sorted(uses, key=lambda edit: (-uses[edit], edit))
    place = {edit: index for index, edit in enumerate(edits)}
    rows, now = {}, _rows(record)
    for kind, of_kind in history["rows"].items():
        for row_id, marks in of_kind.items():
            held = _values(kind, now[kind][row_id])
            written = [place[mark] for name, mark in marks.items() if name != "born"]
            most = max(sorted(set(written)), key=written.count, default=0)
            entry = {name: place[mark] for name, mark in marks.items() if name != "born" and (place[mark] != most or name not in held)}
            born = sorted([place[uid.split(":", 1)[0]], uid.split(":", 1)[1]] for uid in marks["born"])
            if most:
                entry["at"] = most
            if born != [[most, row_id]]:
                entry["born"] = born
            if entry:
                rows.setdefault(kind, {})[row_id] = entry
    return {"edits": edits, "rows": rows}


def decode(data, record):
    """The history that encode() wrote for record. Raises ValueError for anything else."""
    edits, rows = data["edits"], {}
    if not isinstance(edits, list) or not all(isinstance(edit, str) and EDIT_NAME.fullmatch(edit) for edit in edits):
        raise ValueError("edits")

    def edit(place):
        if type(place) is not int or not 0 <= place < len(edits):
            raise ValueError("place of an edit")
        return edits[place]

    for kind, of_kind in _rows(record).items():
        rows[kind] = {}
        for row_id, row in of_kind.items():
            entry = dict(data["rows"].get(kind, {}).get(row_id, {}))
            most = entry.pop("at", 0)
            born = {"%s:%s" % (edit(place), name) for place, name in entry.pop("born", [[most, row_id]])}
            marks = {name: edit(most) for name in _values(kind, row)}
            marks.update({name: edit(place) for name, place in entry.items()})
            rows[kind][row_id] = dict(marks, born=born)
    return {"edits": set(edits), "rows": rows}


# ------------------------------------------------------------ join


class _Side:
    """One copy: its rows and history, and the names its rows go by while the two copies are compared."""

    def __init__(self, record, history):
        self.rows, self.edits = _rows(record), history["edits"]
        self.marks = {kind: {row_id: dict(marks) for row_id, marks in of_kind.items()}
                      for kind, of_kind in history["rows"].items()}
        self.names = {kind: {row_id: min(marks["born"]) for row_id, marks in self.marks[kind].items()} for kind in self.rows}

    def link(self, kind, row_id):
        name = self.names[kind].get(row_id)
        return row_id if name is None else "%s%s%s%s" % (LINK, kind, LINK, name)

    def values(self, kind, row_id):
        """The row's values, each link by the name of the row it means, so both copies' values compare."""
        return _values(kind, _relink(kind, self.rows[kind][row_id], self.link))


def _pair(here, there):
    """{kind: {id here: id there}} for the rows that are one decision, giving both the same name: rows born as
    one, then rows recorded twice with every value equal."""
    pairs = {TOP: {TOP: TOP}}
    for kind in ROWS:
        owner = {uid: row_id for row_id in there.rows[kind] for uid in there.marks[kind][row_id]["born"]}
        pairs[kind] = {}
        for row_id in sorted(here.rows[kind], key=natural):
            found = sorted({owner[uid] for uid in here.marks[kind][row_id]["born"] if uid in owner}
                           - set(pairs[kind].values()), key=natural)
            if found:
                pairs[kind][row_id] = found[0]
        claimed = {uid for ours, theirs in pairs[kind].items()
                   for uid in here.marks[kind][ours]["born"] | there.marks[kind][theirs]["born"]}
        for side, paired in ((here, set(pairs[kind])), (there, set(pairs[kind].values()))):
            for row_id in set(side.rows[kind]) - paired:
                born = side.marks[kind][row_id]["born"]
                side.marks[kind][row_id]["born"] = born - claimed or {min(born) + "'"}
                side.names[kind][row_id] = min(side.marks[kind][row_id]["born"])
    more = True
    while more:
        more = False
        for kind in ROWS:
            for ours, theirs in pairs[kind].items():
                here.names[kind][ours] = there.names[kind][theirs] = min(
                    here.marks[kind][ours]["born"] | there.marks[kind][theirs]["born"])
        for kind in ROWS:
            equal = {}
            for row_id in sorted(set(there.rows[kind]) - set(pairs[kind].values()), key=natural, reverse=True):
                equal.setdefault(digest(dict(there.values(kind, row_id), id=None)), []).append(row_id)
            for row_id in sorted(set(here.rows[kind]) - set(pairs[kind]), key=natural):
                found = equal.get(digest(dict(here.values(kind, row_id), id=None)))
                if found:
                    pairs[kind][row_id] = found.pop()
                    more = True
    return pairs


def _later(ours, theirs, mark, their_mark, here, there):
    """("here" or "there", the edit) for the copy whose value stands, or (None, NEW) when both changed it."""
    behind = mark is None or mark in there.edits
    ahead = their_mark is None or their_mark in here.edits
    if ours == theirs:
        if behind == ahead:
            return "here", max(filter(None, (mark, their_mark)), default=NEW)
        return ("there", their_mark) if behind else ("here", mark)
    if behind == ahead:
        return None, NEW
    return ("there", their_mark) if behind else ("here", mark)


def _settle(kind, ours, theirs, marks, their_marks, here, there, prefer, breaking):
    """(values, marks, notes for the user, whether the user has to choose) of one row both copies hold."""
    values, out, took, review, open_ = {}, {}, {}, [], False
    sides = {"here": ours, "there": theirs}
    for name in dict.fromkeys([*ours, *theirs, *marks, *their_marks]):
        one, other = ours.get(name), theirs.get(name)
        side, mark = _later(one, other, marks.get(name), their_marks.get(name), here, there)
        if name in breaking and one != other and side != prefer:
            side, mark = prefer, NEW
            review.append("%s taken from the side you preferred" % name)
        elif side is None and kind == "items" and name == "status":
            values[name], out[name], took[name] = "uncertain", NEW, None
            review.append("%s on one computer, %s on the other; now uncertain, so ask the user which stands"
                          % tuple(sorted((one, other))))
            continue
        elif side is None and name == "replaces":
            values[name], out[name] = sorted(set(one or ()) | set(other or ())), NEW
            continue
        elif side is None and name in ("id", "ref"):
            values[name], out[name] = min(filter(None, (one, other)), key=natural if name == "id" else str), NEW
            continue
        elif side is None:
            side, open_ = prefer or "here", open_ or not prefer
        values[name], out[name], took[name] = sides[side].get(name), mark, side
    if kind == "items" and values["status"] != "uncertain" and not any(
            values["words"] == side["words"] and values["status"] == side["status"] for side in (ours, theirs)):
        # Nobody gave this status to these words.
        values["status"], out["status"] = "uncertain", NEW
        review.append("its words changed on one computer and its status on the other; now uncertain, so ask the "
                      "user whether it stands")
    return values, out, review, open_


def _rivals(here, there):
    """(replaced item, the items that replace it) by name, where each copy holds a replacement the other lacks."""
    def replacing(side):
        found = {}
        for row_id in side.rows["items"]:
            for ref in side.values("items", row_id)["replaces"] or ():
                found.setdefault(ref, set()).add(side.link("items", row_id))
        return found

    ours, theirs = replacing(here), replacing(there)
    for ref in set(ours) & set(theirs):
        if ours[ref] - theirs[ref] and theirs[ref] - ours[ref]:
            yield ref, ours[ref] | theirs[ref]


def _twice(items):
    """A line for each decision that both copies hold as separate rows, in the same words but another status."""
    alone = {}
    for row in items:
        if row["ids"][0] is None:
            alone[digest(row["values"]["words"])] = row
    for row in items:
        other = alone.get(digest(row["values"]["words"])) if row["ids"][1] is None else None
        if other and other["values"]["status"] != row["values"]["status"]:
            ids = sorted((row["values"]["id"], other["values"]["id"]), key=natural)
            yield "%s and %s: the same words, recorded apart with different statuses; ask the user which stands" % tuple(ids)


def _in_order(rows):
    """rows so that each copy's order holds, because a later instruction can change an earlier one; rows that only
    one copy has go by id."""
    chains = [sorted((row for row in rows if row["at"][side] is not None), key=lambda row: row["at"][side])
              for side in (0, 1)]
    ordered = []
    while any(chains):
        heads = [chain[0] for chain in chains if chain]
        free = [row for row in heads if all(row is chain[0] or row["at"][side] is None
                                            for side, chain in enumerate(chains) if chain)] or heads
        ordered.append(min(free, key=lambda row: natural(row["values"]["id"])))
        chains = [[row for row in chain if row is not ordered[-1]] for chain in chains]
    return ordered


def join(ours, our_history, theirs, their_history, prefer=None, whole=False):
    """(joined record, its history, notes). Both computers reach the same record whichever joins first.

    It drops no row and approves nothing. notes holds "renamed" [(kind, side, old id, new id)], "review" [lines for
    the user] and "came" {item id: (its id here, its id there)}, with None where a copy did not have it.
    prefer ("here" or "there") settles what no rule can; without it, Unsettled is raised. whole takes every
    replacement, dropped check and status a dropped check rests on from that side where they differ: only through
    these can two valid copies join into an invalid one.
    """
    here, there = _Side(ours, our_history), _Side(theirs, their_history)
    pairs = _pair(here, there)
    unsettled, joined = [], {}
    dropping = {side.names["items"].get(check.get("dropped_by")) for side in (here, there)
                for check in side.rows["checks"].values()} if whole else ()
    for kind in (TOP,) + ROWS:
        joined[kind] = []
        places = [{row_id: place for place, row_id in enumerate(side.rows[kind])} for side in (here, there)]
        known = {theirs_id: ours_id for ours_id, theirs_id in pairs[kind].items()}
        for our_id, their_id in [(row_id, pairs[kind].get(row_id)) for row_id in here.rows[kind]] + [
                (None, row_id) for row_id in there.rows[kind] if row_id not in known]:
            if our_id is None or their_id is None:
                side, row_id = (there, their_id) if our_id is None else (here, our_id)
                values, marks, lines = side.values(kind, row_id), dict(side.marks[kind][row_id]), []
                born = marks.pop("born")
            else:
                our_marks, their_marks = dict(here.marks[kind][our_id]), dict(there.marks[kind][their_id])
                born = our_marks.pop("born") | their_marks.pop("born")
                breaking = ("replaces", "dropped_by") if whole else ()
                if here.names[kind][our_id] in dropping:
                    breaking += ("status",)
                values, marks, lines, open_ = _settle(kind, here.values(kind, our_id), there.values(kind, their_id),
                                                      our_marks, their_marks, here, there, prefer, breaking)
                if open_:
                    unsettled.append("%s %s" % (kind[:-1], values["id"]) if kind != TOP else ", ".join(
                        name for name in values if marks[name] is NEW))
            joined[kind].append({"values": values, "marks": dict(marks, born=born), "ids": (our_id, their_id),
                                 "at": (places[0].get(our_id), places[1].get(their_id)), "name": min(born), "review": lines})
    if unsettled:
        raise Unsettled(unsettled)

    ids, renamed = {}, []
    for kind in ROWS:
        used, taken = set(), set(here.rows[kind]) | set(there.rows[kind])
        for row in sorted(joined[kind], key=lambda row: (None in row["ids"], row["name"], natural(row["values"]["id"]))):
            row_id = row["values"]["id"]
            if row_id in used:
                row["values"]["id"] = row_id = free_id(taken, row_id)
                row["marks"]["id"] = NEW
            used.add(row_id)
            taken.add(row_id)
            ids["%s%s%s%s" % (LINK, kind, LINK, row["name"])] = row_id
            renamed += [(kind, side, old, row_id) for side, old in zip(("here", "there"), row["ids"]) if old not in (None, row_id)]

    def named(_kind, link):
        return ids.get(link, link)

    out = _row(TOP, joined[TOP][0]["values"], here.rows[TOP][TOP])
    marks = {TOP: {TOP: joined[TOP][0]["marks"]}}
    for kind in ROWS:
        marks[kind] = {row["values"]["id"]: row["marks"] for row in joined[kind]}
        if ours.get(kind) is None and theirs.get(kind) is None:
            continue
        out[kind] = []
        for row in _in_order(joined[kind]):
            like = here.rows[kind].get(row["ids"][0]) or there.rows[kind][row["ids"][1]]
            out[kind].append(_relink(kind, _row(kind, row["values"], like), named))
    review = ["%s: %s" % (row["values"]["id"], line) for kind in ROWS for row in joined[kind] for line in row["review"]]
    review += sorted("%s: replaced by %s, decided on different computers; ask the user which stands"
                     % (ids.get(ref, ref), " and ".join(sorted((ids[name] for name in rivals), key=natural)))
                     for ref, rivals in _rivals(here, there))
    review += _twice(joined["items"])
    edits = here.edits | there.edits
    fresh = any(mark is NEW for of_kind in marks.values() for row in of_kind.values() for mark in row.values())
    history = _name_edit(marks, edits, out) if fresh else {"edits": edits, "rows": marks}
    return out, history, {"renamed": renamed, "review": review,
                          "came": {row["values"]["id"]: row["ids"] for row in joined["items"]}}
