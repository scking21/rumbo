"""Three deterministic editors. Their complete input is a request, view and current document."""
from dataclasses import dataclass
import re

from transport import PatchError, apply, pointer, read


class Unresolved(ValueError):
    pass


class Missing(Unresolved):
    pass


@dataclass(frozen=True)
class Selector:
    kind: str
    value: object
    live: bool = False


@dataclass(frozen=True)
class Request:
    row: Selector
    column: Selector
    value: str
    old: str | None


ORDINALS = {'first': 0, 'second': 1, 'third': 2, 'fourth': 3, 'fifth': 4,
            '1st': 0, '2nd': 1, '3rd': 2, '4th': 3, '5th': 4}
ALIASES = {'assignee': 'owner', 'deadline': 'due', 'location': 'room', 'name': 'title'}


def selector(words, axis):
    text = words.strip().strip(',').strip()
    live = bool(re.search(r'\b(?:new|current|currently|newly added)\b', re.sub(r'"[^"]*"', '', text), re.I))
    ordinal = re.fullmatch(r'(?:the )?(?:current(?:ly)? )?(\w+) (?:row|column|field|item|entry)', text, re.I)
    if ordinal and ordinal[1].lower() in ORDINALS:
        return Selector('ordinal', ORDINALS[ordinal[1].lower()], live)
    ids = re.fullmatch(r'(?:the )?(?:(?:row|item|ticket|entry) )?#([\w.-]+)', text, re.I)
    if ids:
        return Selector('id', ids[1], live)
    quoted = re.fullmatch(r'(?:the )?(?:(?:newly added|new|current) )?(?:(?:row|item|column|field|entry)(?: named| called)? )?"([^"]+)"(?: (?:row|item|column|field|entry))?', text, re.I)
    if quoted:
        return Selector('label', quoted[1], live)
    if '"' not in text and re.fullmatch(r"[\w /'-]+", text):
        label = re.sub(r'^(?:the )|(?: (?:column|field))$', '', text, flags=re.I).strip()
        return Selector('label', label, live)
    raise Unresolved(f'unreadable {axis} selector')


ROW = r'(?P<row>.+?)'
FIELD = r'(?P<column>.+?)'
VALUE = r'"(?P<value>[^"]*)"'
OLD = r'"(?P<old>[^"]*)"'
FORMS = [
    (rf'(?:for|in) {ROW},\s*(?:set|change|update|switch) {FIELD}(?: from {OLD})? to {VALUE}', None),
    (rf'(?:set|change|update|switch) {FIELD} (?:on|for|of|in) {ROW}(?: from {OLD})? to {VALUE}', None),
    (rf'give {ROW} (?:a|an) {FIELD} of {VALUE}', None),
    (rf'make {VALUE} the {FIELD} for {ROW}', None),
    (rf'assign {ROW} to {VALUE}', 'Owner'),
    (rf'(?:reschedule|postpone) {ROW} to {VALUE}', 'Due'),
    (rf'(?:set|change|update) {ROW}(?:\'s|’s) {FIELD} to {VALUE}', None),
    (rf'(?:rename|retitle) {ROW} to {VALUE}', 'Title'),
]


def decode(words):
    clean = re.sub(r'^please\s+', '', words.strip().rstrip('.!?'), flags=re.I)
    for pattern, implied_field in FORMS:
        match = re.fullmatch(pattern, clean, re.I)
        if match:
            parts = match.groupdict()
            return Request(selector(parts['row'], 'row'), selector(implied_field or parts['column'], 'column'),
                           parts['value'], parts.get('old'))
    raise Unresolved('unrecognized request wording')


def unique(entries, key, value, folded=False):
    matches = []
    for i, entry in enumerate(entries):
        existing = entry.get(key)
        if folded and isinstance(existing, str):
            same = existing.casefold() == value.casefold()
        else:
            same = existing == value
        if same:
            matches.append(i)
    if not matches:
        raise Missing(f'missing {key}={value}')
    if len(matches) > 1:
        raise Unresolved(f'nonunique {key}={value}')
    return matches[0]


def locate(entries, desc, key):
    if desc.kind == 'ordinal':
        if desc.value >= len(entries):
            raise Missing('position outside display')
        return desc.value
    if desc.kind == 'id':
        return unique(entries, 'id', desc.value)
    try:
        return unique(entries, key, desc.value, folded=True)
    except Missing:
        conventional = ALIASES.get(desc.value.casefold()) if key == 'label' else None
        if conventional:
            return unique(entries, key, conventional, folded=True)
        raise


def lookup(doc, request):
    return locate(doc['rows'], request.row, 'title'), locate(doc['columns'], request.column, 'label')


def stable(doc, axis, number, current):
    entries = doc[axis]
    identity = entries[number].get('id')
    if identity is None or identity == '':
        raise Unresolved(f'missing stable ID in {axis}')
    unique(entries, 'id', identity)
    return unique(current[axis], 'id', identity)


def cell(doc, loc):
    row, col = loc
    path = pointer('rows', row, doc['columns'][col]['key'])
    return path, read(doc, path)


def save(doc, path, before, request, prior, trace):
    if before != request.value:
        if request.old is not None and before != request.old:
            raise Unresolved('source value disagrees with explicit guard')
        if prior is not None and before != prior:
            raise Unresolved('source value changed after capture')
    ops = [{'op':'test', 'path':path, 'value':before}, {'op':'replace','path':path,'value':request.value}]
    return 'apply', apply(doc, ops), {**trace, 'path':path, 'ops':ops}


def edit(method, words, view, current):
    trace = {}
    try:
        req = decode(words)
        if method == 'snapshot':
            loc = lookup(view, req)
            path, old = cell(view, loc)
            return save(view, path, old, req, None, {'basis':'view'})
        if method == 'anchored':
            orig = lookup(view, req)
            prior = cell(view, orig)[1]
            loc = (stable(view, 'rows', orig[0], current), stable(view, 'columns', orig[1], current))
            for axis, desc, key, pos in [('rows',req.row,'title',0),('columns',req.column,'label',1)]:
                if desc.live and locate(current[axis], desc, key) != loc[pos]:
                    raise Unresolved('explicit live reference differs from captured identity')
            trace['ids'] = [view['rows'][orig[0]]['id'], view['columns'][orig[1]]['id']]
        elif method == 'live':
            loc = lookup(current, req)
            prior = None
            try:
                orig = lookup(view, req)
            except Missing:
                orig = None
            if orig is not None:
                same_target = True
                for axis, pos, desc in [('rows',0,req.row),('columns',1,req.column)]:
                    old_id = view[axis][orig[pos]].get('id')
                    new_id = current[axis][loc[pos]].get('id')
                    if old_id is not None and new_id is not None and old_id != new_id:
                        if not desc.live:
                            raise Unresolved('displayed selector now points to another ID')
                        same_target = False
                if same_target:
                    prior = cell(view, orig)[1]
        else:
            raise ValueError(f'unknown method {method}')
        path, before = cell(current, loc)
        return save(current, path, before, req, prior, trace)
    except (PatchError, Unresolved) as error:
        return 'clarify', current, {**trace, 'reason':str(error)}
