"""Opt-in conservative repair for excerpts from the frozen quote-first view."""
import re

from candidates import provenance as frozen


DECISION = re.compile(
    r"\b(?:authori[sz](?:e[ds]?|ation)|approv(?:e[ds]?|al)|allow(?:ed)?|"
    r"permit(?:ted|s)?|consent(?:ed)?|agree(?:d)?|forbid(?:den)?|prohibit(?:ed)?|"
    r"declin(?:e[ds]?)|den(?:y|ied)|must|may|can|requires?|subject to|contingent)\b", re.I
)
# Split conservatively on terminal punctuation with a plausible sentence start.
# Any displayed subset always requires the full source.
SENTENCE_END = re.compile(r"(?<=[.!?。！？])\s+(?=[A-Z\d“\"「])")


def item_name(row):
    return "Objective" if row.idx < 0 else frozen.label(row.id)


def lookup_for(row):
    return "Read the full quote for " + item_name(row) + " before deciding."


def recover(row, question_terms, budget):
    label = item_name(row)
    if row.historic:
        label += " [historical]"
    scope = " | agent scope " + frozen.encode(row.scope) if row.scope else ""
    full = label + " user " + frozen.encode(row.quote) + scope
    if row.quote and len(full) <= budget:
        return full
    lookup = lookup_for(row)
    if row.historic:
        lookup += " Historical record."
    if len(lookup) > budget:
        return None
    if not row.quote:
        return lookup
    lines = [v for v in SENTENCE_END.split(row.quote) if v.strip()]
    guards = {i for i,s in enumerate(lines) if frozen.GUARD.search(s) or DECISION.search(s)}
    if not guards:
        return lookup
    # Required clauses travel together. If any is too long, suppress the action
    # excerpt as well. A separate lookup is needed even when all lexically
    # recognized clauses fit, since unrestricted prose may express other limits.
    def output(indices):
        return lookup + " Recorded excerpts " + " … ".join(frozen.encode(lines[i]) for i in sorted(indices))

    selected = output(guards)
    if len(selected) > budget:
        return lookup
    other = [(len(set(frozen.tokens(s)) & question_terms), i)
             for i,s in enumerate(lines) if i not in guards]
    if other:
        hits, chosen = max(other, key=lambda x: (x[0], -x[1]))
        if hits:
            anchored = output(guards | {chosen})
            if len(anchored) <= budget:
                return anchored
    return selected


def render(record: dict, question: str, max_chars: int = 1500) -> str:
    cap = max(0, int(max_chars))
    base = frozen.render(record, question, cap)
    original = base.splitlines()
    rows, qterms, _ = frozen.ranked(frozen.records(record), question)
    if not rows:
        return base

    # Only intercept shown excerpts and missing close lexical matches. Keep the
    # frozen view verbatim if it already displays complete quotes for these rows.
    best = max(r.match for r in rows)
    close = [r for r in rows if r.match > 0 and r.match >= .65 * best][:4]
    close_ids = {r.idx for r in close}
    repairs = []
    removed = set()
    for row in rows:
        lead = item_name(row) + " user "
        shown = next((s for s in original if s.startswith(lead)), None)
        if shown and shown.startswith(lead + "excerpts "):
            repairs.append(row)
            removed.add(shown)
        elif shown is None and row.idx in close_ids:
            repairs.append(row)
    if not repairs:
        return base

    lines = []
    remaining = cap
    for i, row in enumerate(repairs):
        # Reserve a traceable read request for the next few relevant entries.
        reserve = sum(len(lookup_for(r)) + 1 for r in repairs[i+1:i+4])
        budget = max(min(remaining, 54), remaining - reserve)
        revised = recover(row, qterms, budget)
        if revised:
            lines.append(revised)
            remaining -= len(revised) + 1
    if not lines:
        message = "Read the full record before deciding."
        return message if len(message) <= cap else ("…" if cap else "")
    skipped = False
    for old in original:
        if old in removed or old.startswith("Recorded user wording first.") or old == "More recorded entries omitted.":
            continue
        if len(old) <= remaining:
            lines.append(old)
            remaining -= len(old) + 1
        else:
            skipped = True
    result = "\n".join(lines)
    omitted = "More recorded entries omitted."
    if len(result) + len(omitted) + 1 <= cap and (
        omitted in original or skipped
    ):
        result += "\n" + omitted
    return result
