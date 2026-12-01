"""Offline question-conditioned acquisition from one authorized Rumbo record.

render scans record fields in memory. It never reads a transcript, calls a model,
opens an artifact, or labels a missing decision as a refusal. Stage 1 indexes the
whole record and recalls possible answers. Stage 2 follows replacements and
field references, and queries all rows for rival states sharing a seed's scope,
source, or distinctive terms. Returned length is in Python Unicode characters.
"""
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from types import SimpleNamespace

STOP = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it its me my of on or our should so than that the their them then there these they this those to was we what when where which who whom why will with would you your about any tell give say said take need here now been really myself yourself please according actual still exactly specific handoff brief next""".split())
REQUEST = set("""decide decision select choose choice chosen approve authorize permit permission agree agreement confirm record right happen clear work task detail information question answer status use want final current request""".split())
IRREGULAR = dict(chose="choose", chosen="choose", selected="select", selection="select", approved="approve", approval="approve", authorised="authorize", authorized="authorize", authorization="authorize", authorisedly="authorize", permitted="permit", paid="pay", sent="send", held="hold", written="write", wrote="write", using="use", decided="decide", deciding="decide", goes="go", bound="bind", chosenone="choose", people="person", indices="index", allowed="allow", ran="run", running="run", deadline="deadline", addresses="address", filed="file", named="name", proposed="propose", planned="plan")
# Weak controlled vocabulary for finding potentially relevant evidence. It
# cannot confer authority or establish equivalence.
CONCEPTS = [
    "approve authorize permit permission allow clear signoff agreed assent",
    "select choose choice pick finalize adopt commit settle decide designate",
    "rollout production release deploy publish live launch distribute external",
    "pilot trial test experiment sample limited evaluation try rehearsal",
    "venue room location place site space destination where",
    "time hour minute schedule slot duration clock start end finish window",
    "deadline due date day month year calendar when",
    "fund fee spend price cost budget amount ceiling cap invoice pay money",
    "file edition version revision document copy attachment",
    "ship send transfer transmit forward deliver distribute delivery",
    "person owner responsible lead assignee who coordinator",
    "channel audience recipient inbox address destination",
    "reject exclude prohibit forbid decline refuse rule ban veto",
    "defer pending wait postpone blocked unresolved uncertain open undecided",
    "prefer preference favor lean like",
    "source cite citation provenance evidence reference verify",
]
CONCEPTS = [set(group.split()) for group in CONCEPTS]
WORD = re.compile(r"[^\W_]+", re.UNICODE)


def lemma(word):
    if word in IRREGULAR:
        return IRREGULAR[word]
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("sses", "ches", "shes", "xes")):
        return word[:-2]
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith("ed"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def words(string, keep_stop=False):
    string = unicodedata.normalize("NFKC", str(string)).casefold()
    return {lemma(w) for w in WORD.findall(string) if keep_stop or w not in STOP}


def concepts(tokens):
    return {i for i, group in enumerate(CONCEPTS) if group & tokens}


def field(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def safe(value):
    """Format data as one quoted string, with record control bytes escaped."""
    return ''.join(('\\u%04x' % ord(c) if unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} else c)
                   for c in json.dumps(str(value), ensure_ascii=False))


def create_row(kind, data, key):
    title = str(data.get("text") or data.get("label") or "")
    quote = str(data.get("quote") or "")
    scope = str(data.get("scope") or "")
    status = str(data.get("status") or data.get("kind") or "")
    extra = ""
    if kind == "check":
        extra = " ".join(k + "=" + field(data[k]) for k in ("start", "segments_min", "end", "end_next_day", "first", "second", "amounts", "total_cap", "item_cap") if k in data)
    if kind == "outcome":
        extra = " ".join(k + "=" + field(data[k]) for k in ("owner", "acceptance", "next_action", "blocker", "restart_trigger", "evidence") if k in data)
    ident = str(data.get("id") or kind)
    identifiers = words(ident)
    title_terms = words(title)
    scope_terms = words(scope)
    body = title_terms | words(quote) | scope_terms | words(extra)
    return SimpleNamespace(kind=kind, data=data, key=key, ident=ident, title=title, quote=quote, scope=scope,
                           status=status, extra=extra, body=body, title_terms=title_terms, scope_terms=scope_terms,
                           terms=body | identifiers | words(status), concepts=concepts(body | words(status)),
                           retired=False, replaces=[], successors=[], links=set())


def construct(record):
    rows = []
    by_id = {}
    objective = record.get("objective")
    if isinstance(objective, dict):
        rows.append(create_row("objective", objective, len(rows)))
    if record.get("target"):
        rows.append(create_row("target", {"text": record["target"]}, len(rows)))
    for kind in ("item", "check", "outcome"):
        for data in record.get(kind + "s") or []:
            if isinstance(data, dict):
                row = create_row(kind, data, len(rows))
                by_id[kind, row.ident] = row
                rows.append(row)
    for row in rows:
        for old_id in row.data.get("replaces") or []:
            old = by_id.get((row.kind, old_id))
            if old is not None:
                old.retired = True
                old.successors.append(row.key)
                row.replaces.append(old.key)
        if row.kind == "check":
            dropped = by_id.get(("item", row.data.get("dropped_by")))
            if dropped is not None:
                row.retired = True
                row.successors.append(dropped.key)
        for kind, ref in ([("item", r) for r in row.data.get("refs") or []] +
                          [("check", r) for r in row.data.get("required_checks") or []]):
            dest = by_id.get((kind, ref))
            if dest is not None:
                row.links.add(dest.key)
                dest.links.add(row.key)
    return rows


def acquire(record, question):
    rows = construct(record)
    q = words(question)
    q_concepts = concepts(words(question, True))
    counts = Counter(w for row in rows for w in row.terms)
    n = len(rows)
    def weight(w):
        return max(.25, math.log(1 + (n + 1) / (counts[w] + .5))) * (.34 if w in REQUEST else 1)
    query_scores = []
    for row in rows:
        hit = q & row.terms
        lexical = sum(weight(w) * (1.25 if w in row.scope_terms or w in row.title_terms else 1)
                      for w in sorted(hit))
        semantic = len(row.concepts & q_concepts) * .55
        score = lexical + semantic
        if row.kind in ("target", "objective"):
            score *= .76
        query_scores.append(score)
    first = sorted(range(n), key=lambda k: (-query_scores[k], k))
    seeds = [k for k in first if query_scores[k] > 0 and rows[k].kind not in ("objective", "target")][:4]
    if not seeds:
        seeds = [k for k in first if query_scores[k] > 0][:2]
    # Query again for other scopes, statuses and revisions of the candidate.
    # Seed count is capped, independently of record size.
    boost = [0.0] * n
    for j, k in enumerate(seeds):
        seed = rows[k]
        strong = (seed.body - REQUEST - q) if seed.kind not in ("objective", "target") else set()
        strong = {w for w in strong if counts[w] <= max(3, .28*n) and len(w) > 2}
        seed_scale = (1 / (1 + .18*j))
        for row in rows:
            if row.key == k:
                continue
            shared = sorted(strong & row.body, key=lambda w: (-weight(w), w))
            scope_overlap = sorted(seed.scope_terms & row.scope_terms - REQUEST)
            affinity = sum(weight(w) for w in shared[:3]) * .38
            affinity += min(2.8, sum(weight(w) for w in scope_overlap) * .45)
            if seed.data.get("ref") and seed.data["ref"] == row.data.get("ref"):
                affinity += 1.2
            if row.key in seed.links:
                affinity += 3 + .5 * query_scores[k]
            boost[row.key] = max(boost[row.key], seed_scale * affinity)
        # A query may use an old name. Follow explicit history all the way to
        # the current revision. An archive mention by itself is never current.
        todo = list(seed.successors)
        seen = {k}
        while todo:
            successor = todo.pop()
            if successor not in seen:
                seen.add(successor)
                boost[successor] = max(boost[successor], query_scores[k] + 2)
                todo.extend(rows[successor].successors)
    scores = [s+b for s,b in zip(query_scores, boost)]
    return rows, scores, q, query_scores


def shorten(value, allowed, q):
    """Use a labeled excerpt only for oversized fields; never cut a status."""
    if len(safe(value)) <= allowed:
        return safe(value)
    if allowed < 26:
        return None
    parts = re.split(r'(?<=[.!?])\s+|\n+', value)
    if len(parts) > 1:
        best = max(range(len(parts)), key=lambda i: (len(words(parts[i]) & q), -i))
        excerpt = parts[best]
        if len(safe(excerpt)) + 9 <= allowed:
            return "excerpt " + safe(excerpt)
    # Keep both ends to retain compact trailing qualifiers.
    each = max(3, (allowed - 22)//2)
    while each:
        result = 'excerpt ' + safe(value[:each] + ' […] ' + value[-each:])
        if len(result) <= allowed:
            return result
        each //= 2
    return None


def citation(row, q, allocation):
    identity = safe(row.ident)
    if len(identity) > 70:
        return None
    prefix = (row.kind + " " + identity + (" [" + safe(row.status)[1:-1] + "]" if row.status else ""))
    if row.kind == "check":
        prefix += " (recorded inputs)"
    if row.kind == "outcome":
        prefix += " (recorded state)"
    if row.data.get("ref"):
        ref = safe(row.data["ref"])
        if len(ref) < 54:
            prefix += " @" + ref
    if row.scope:
        prefix += " scope=" + safe(row.scope)
    # Scope, status, identity and quote of a row stay together. Larger fields
    # get explicit excerpt labels. Prioritize the quote if paraphrase competes.
    lines = [prefix]
    if row.quote and row.title.strip().casefold().rstrip('.') != row.quote.strip().casefold().rstrip('.'):
        fields = [("words",row.quote), ("summary",row.title)]
    elif row.quote:
        fields = [("words",row.quote)]
    else:
        fields = [("text",row.title)]
    if row.extra:
        fields = [("details",row.extra)] + fields
    for i,(name,value) in enumerate(fields):
        if not value:
            continue
        space = allocation - sum(map(len, lines)) - len(lines) - len(name) - 1
        snippet = shorten(value, space, q)
        if snippet:
            lines.append(name + "=" + snippet)
    return " ".join(lines) if len(lines)>1 else None


def render(record, question, limit=1500):
    limit = max(0, int(limit))
    if not limit:
        return ""
    rows, scores, q, primary = acquire(record, question)
    rank = sorted((row for row in rows if not row.retired), key=lambda row: (-scores[row.key], row.key))
    pertinent = [row for row in rank if scores[row.key] > 0]
    lead = next((row for row in pertinent if row.kind == "item"), None)
    header = "Full-record lookup. Recorded evidence for this question:"
    guide = ""
    if not pertinent:
        guide = "No matching evidence located. If the work requires that choice, ask for it. Missing evidence leaves authorization unknown."
    elif lead and lead.status in {"uncertain","exploring","preference","draft","deferred","authorized","rejected"}:
        guide = {"uncertain":"Read the unresolved point against any scoped decision below. If it remains necessary, ask which interpretation the user intends.",
                 "exploring":"An option was explored. For an action requiring a choice, look for a selection in the same scope.",
                 "preference":"Separate a stated preference from any selection for the requested scope.",
                 "draft":"Distinguish authority to prepare a draft from authority for subsequent actions.",
                 "deferred":"Check what is deferred and the event or scope that would change it.",
                 "authorized":"Use the exact stage and scope of the recorded permission. A broader necessary action needs its own authority.",
                 "rejected":"An exclusion settles the named scope. A choice among remaining options requires separate evidence."}[lead.status]
    else:
        guide = "Use the quoted action and scope. Where a necessary choice has competing readings, identify the unresolved choice."
    lines = [header, guide]
    # Reserve display for distinct relevant rows before spending it on a long
    # passage. Include all current rows if the candidate pool is small.
    eligible = [row for row in rank if scores[row.key] > 0 or len(rank) <= 8]
    if not eligible:
        eligible = rank[:4]
    remaining = limit - len("\n".join(lines))
    selected = []
    for row in eligible:
        allocation = min(remaining-1, max(245, min(630, limit//2)))
        line = citation(row, q, allocation)
        if line is not None and len(line)+1 <= remaining:
            selected.append(line)
            remaining -= len(line)+1
    if not selected and eligible and limit > 48:
        # At miniature caps a citation has priority over the explanatory frame.
        for row in eligible:
            line = citation(row, q, limit)
            if line:
                return line
    if not selected and len("\n".join(lines)) > limit:
        return "Insufficient room for record evidence."[:limit]
    return "\n".join(lines + selected)[:limit]
