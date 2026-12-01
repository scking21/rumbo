"""A compact, question-directed display of quoted user evidence from a v1 record."""
from collections import Counter
from dataclasses import dataclass
import json
import math
import re


STOP = set("""
a an the which where on into in and or be being is was were are as at to for from by
has had have does do did would should can could will may i we you they their our my me
of with what how who whom that this those these it its there any whether please give tell
about exactly actually really user users next now work analyst worker recorded record
question agreed decision decisions decided current carry forward need needs requested
brief handoff task plan approach before after handle get going go us has been your
""".split())

LEXICON = {}
for group in (
    'send sent sending email emailing emailed mail notify notifying notification contact contacting',
    'release releasing released launch launched publish published publishing post posted deploy deployed deployment',
    'draft drafting drafted sketch mock mockup mockups',
    'approval approvals approve approved authorize authorized permission consent clearance cleared authorize signoff',
    'spend spending cost costs price pricing fee budget money paid payment financial amount',
    'date deadline due timing when schedule scheduled date dates',
    'select selected choose chose chosen choosing pick picked option options choice choices',
    'review reviewer reviewers reviewing reviewed',
    'limit limited limits restricted restrict restriction restrictions constraint constraints boundary boundaries caps cap',
    'trial pilot test testing experiment experimental preview',
    'private privately internal internally',
    'public publicly external externally',
):
    terms = group.split()
    for term in terms:
        LEXICON[term] = terms[0]

WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?", re.UNICODE)
GUARD = re.compile(
    r"\b(?:only|except|unless|until|pending|provided|conditional|instead|however|but|otherwise|"
    r"without|never|cannot|no|not|neither|beforehand|afterward|at most|at least|up to|hold off|"
    r"once|if|rather than|just for|even if|outside|inside|still|yet|provisional|off limits|"
    r"permanent|hold|pause|draft|pilot|permission|sign.off|rather|wait|exclude|excluding)\b|n['’]t\b", re.I)
HISTORY = re.compile(r"\b(?:previously|originally|history|historical|superseded|formerly|original decision|used to)\b", re.I)
OVERVIEW = re.compile(r"\b(?:brief|handoff|overview|everything|summarize|carry forward|next (?:analyst|worker|agent))\b", re.I)


def term(word):
    word = word.casefold().replace("’", "'")
    if word.endswith("'s"):
        word = word[:-2]
    if word in LEXICON:
        return LEXICON[word]
    if len(word) > 5 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    return word


def tokens(source):
    return [w for m in WORD.finditer(source) if (w := term(m[0])) not in STOP]


def encode(source):
    string = json.dumps(source, ensure_ascii=False)
    if not string.isprintable():
        string = ''.join(c if c.isprintable() else json.dumps(c)[1:-1] for c in string)
    return string


def label(source):
    return source if re.fullmatch(r"[\w.-]+", source) else encode(source)


@dataclass
class Entry:
    id: str
    quote: str
    summary: str
    scope: str
    status: str
    replaces: tuple
    idx: int
    historic: bool = False

    def __post_init__(self):
        self.qwords = set(tokens(self.quote))
        self.swords = set(tokens(self.summary))
        self.cwords = set(tokens(self.scope))
        self.words = self.qwords | self.swords | self.cwords
        self.score = 0.0
        self.match = 0.0


def records(record):
    items = [r for r in record.get("items", ()) if isinstance(r, dict)]
    retired = {ref for item in items for ref in (item.get("replaces") or [])}
    entries = []
    for index, item in enumerate(items):
        rid = str(item.get("id", ""))
        entries.append(Entry(rid, item.get("quote", "") or "", item.get("text", "") or "",
                             item.get("scope", "") or "", item.get("status", "") or "",
                             tuple(item.get("replaces") or []), index,
                             rid in retired or item.get("status") == "done"))
    objective = record.get("objective") or {}
    if isinstance(objective, dict) and objective.get("quote"):
        entries.append(Entry("Objective", objective["quote"], objective.get("text", "") or "",
                             "", "", (), -1))
    return entries


def ranked(entries, question):
    qterms = set(tokens(question))
    counts = Counter(word for row in entries for word in row.words)
    count = len(entries)
    weights = {word: 1 + math.log((count + 1) / (freq + 1)) for word, freq in counts.items()}
    pairs = [set(pair) for pair in zip(tokens(question), tokens(question)[1:]) if len(set(pair)) == 2]
    broad = not (qterms & weights.keys()) or bool(OVERVIEW.search(question))
    history = bool(HISTORY.search(question))
    byid = {row.id: row for row in entries if row.idx >= 0}
    for row in entries:
        matches = qterms & row.words
        row.match = sum(weights[w] * (1 + .25*(w in row.qwords) + .18*(w in row.cwords) +
                                     .1*(w in row.swords)) for w in matches)
        row.match += .7 * sum(1 for pair in pairs if pair <= row.qwords or pair <= row.swords)
        if row.id.casefold() in {m[0].casefold() for m in WORD.finditer(question)} and row.idx >= 0:
            row.match += 12
        row.score = row.match
        row.score += min(2.5, .62*len(set(x[0].lower() for x in GUARD.finditer(row.quote))))
        row.score += .45 * bool(re.search(r"\d", row.quote)) + .5 * bool(row.scope)
        if row.idx < 0:
            row.score += 2.0 if broad else .4
        if row.historic:
            row.score -= 2.0
    for row in entries:
        # An old name may appear only in a replaced item. Its successor is the source
        # for current wording, regardless of the old item's match score.
        prior = max((byid[ref].match for ref in row.replaces if ref in byid), default=0)
        row.score += .75 * max(0, prior-row.match)
    pool = [r for r in entries if not r.historic or history]
    if not pool:
        return [], qterms, weights
    # A second scoped item can qualify an approval. Prefer peers explicitly tied
    # to the question's lead hit; extremely common vocabulary does not pick peers.
    lead = max(pool, key=lambda r: (r.score, r.idx))
    for row in pool:
        if row is lead or lead.match <= 0:
            continue
        both = row.words & lead.words
        informative = {w for w in both if counts[w] < max(3, .45*count)}
        best = sorted((weights[w] for w in informative), reverse=True)[:3]
        if (qterms & both) and best:
            row.score += min(2.5, sum(best)*.26)
        elif len(best) >= 2:
            row.score += min(2., sum(best)*.22)
    return sorted(pool, key=lambda r: (-r.score, -(r.idx == -1), -r.idx)), qterms, weights


def passages(s):
    """Verbatim sentences/clauses, split only at visible boundaries."""
    cuts = [0]
    for m in re.finditer(r"(?<=[.!?;。！？])\s+|\s*\n+\s*", s):
        cuts.extend((m.start(), m.end()))
    cuts.append(len(s))
    segs = [(lo, hi) for lo, hi in zip(cuts[::2], cuts[1::2]) if s[lo:hi].strip()]
    return segs


def fragments(row, qterms, weights, budget):
    """Return exact, separately quoted excerpts. Quotes are never spliced together."""
    quote = row.quote
    encoded = encode(quote)
    if len(encoded) <= budget:
        return encoded
    prefix = "excerpts "
    room = budget - len(prefix)
    if room < 36:
        return None
    segs = passages(quote)
    # For long, indivisible sentences, keep bounding phrases separately visible.
    spans = []
    window = max(35, min(180, int(room * .47)))
    for lo, hi in segs:
        seg = quote[lo:hi]
        if len(encode(seg)) < room * .85:
            spans.append((lo, hi))
            continue
        words = list(re.finditer(r"\S+", seg))
        start = 0
        while start < len(words):
            stop = start + 1
            while stop < len(words) and words[stop].end() - words[start].start() <= window:
                stop += 1
            spans.append((lo+words[start].start(), lo+words[stop-1].end()))
            if stop == len(words):
                break
            start += max(1, (stop-start)*2//3)

    evidence = []
    for lo, hi in spans:
        snippet = quote[lo:hi]
        size = len(encode(snippet)) + 3
        if size > room + 3:
            continue
        words = set(tokens(snippet))
        hits = words & qterms
        guard = {m[0].casefold() for m in GUARD.finditer(snippet)}
        match = sum(weights.get(w, 1) for w in hits)
        score = 1 + match*1.25 + min(8, len(guard)*2.2)
        score += min(4, .75*len(words & (row.swords | row.cwords)))
        score += (lo == 0) * 1.3 + (hi == len(quote)) * 2.1
        score += bool(re.search(r"\d", snippet))*.8
        evidence.append((lo, hi, size, score, words, guard))
    chosen, seen, seen_guards = [], set(), set()
    while evidence:
        best = max(evidence, key=lambda it: it[3] - .8*len(seen & it[4] & qterms)
                   - 1.7*len(seen_guards & it[5]) - 2*len(seen & it[4])/max(1,len(it[4])))
        evidence.remove(best)
        lo, hi, size, _, words, guards = best
        cost = size if chosen else size-3
        if cost > room or any(a < hi and lo < b for a, b in chosen):
            continue
        chosen.append((lo, hi))
        seen.update(words)
        seen_guards.update(guards)
        room -= cost
        if room < 14 or len(chosen) >= 5:
            break
    if not chosen:
        return None
    return prefix + " … ".join(encode(quote[lo:hi]) for lo, hi in sorted(chosen))


def line(row, cap, qterms, weights):
    name = "Objective" if row.idx < 0 else label(row.id)
    status = "historical " + row.status if row.historic else row.status
    note = (" | agent [" + label(status) + "]") if status else ""
    scope = (" scope " + encode(row.scope)) if row.scope else ""
    prior = (" replaces " + ",".join(map(label,row.replaces))) if row.replaces else ""
    summary = (" " + encode(row.summary)) if row.summary and row.summary != row.quote else ""
    if row.idx < 0 and summary:
        summary = " | agent" + summary
    lead = name + " user "
    variants = [
        (note + scope + prior + summary, 54),
        (note + scope + prior, 42),
        (note + scope, 40),
        (note + (" [scope omitted]" if scope else ""), 33),
        ((" [historical]" if row.historic else "") + (" [scope omitted]" if scope else ""), 32),
    ]
    # Prefer complete source paired with metadata. If it cannot fit, preserve
    # source before the summary, using some of the row's budget for scope.
    quote = encode(row.quote)
    for annotation, _ in variants:
        if len(lead) + len(quote) + len(annotation) <= cap:
            return lead + quote + annotation
    for annotation, minimum in variants:
        available = cap - len(lead) - len(annotation)
        # Long agent summaries must not squeeze out the actual wording.
        if available < max(minimum, min(170, int(cap*.56))):
            continue
        display = fragments(row, qterms, weights, available)
        if display:
            return lead + display + annotation
    return None


def render(record: dict, question: str, limit: int = 1500) -> str:
    limit = max(0, int(limit))
    if not limit:
        return ""
    rows, qterms, weights = ranked(records(record), question)
    if not rows:
        message = "No current recorded user wording."
        return message if len(message) <= limit else ""
    header = "Recorded user wording first. Agent annotations describe the record."
    lines = [header] if limit >= 450 else []
    remaining = limit - sum(len(x) for x in lines)
    used = []
    shared = set()
    for row in rows:
        room = remaining - bool(lines)
        if room < 20:
            break
        key = (row.quote, row.scope, row.summary, row.status, row.historic)
        if key in shared:
            continue
        # Diversify the first screen, including a competitor when it has a
        # different scope or status. Use the full budget for a single source.
        outstanding = len(rows) - len(used)
        share = .57 if not used else .43
        cap = room if outstanding <= 1 else min(room, max(84, int(limit*share)))
        result = line(row, cap, qterms, weights)
        if not result:
            continue
        shared.add(key)
        used.append((row, len(lines)))
        lines.append(result)
        remaining = room - len(result)
    # Spend residual room on full quotes and annotation, in relevance order.
    for row, index in used:
        cap = remaining + len(lines[index])
        replacement = line(row, cap, qterms, weights)
        if replacement and len(replacement) >= len(lines[index]):
            remaining -= len(replacement)-len(lines[index])
            lines[index] = replacement
    if len(used) < len(rows):
        marker = "More recorded entries omitted."
        if remaining >= len(marker) + bool(lines):
            lines.append(marker)
    return "\n".join(lines)
