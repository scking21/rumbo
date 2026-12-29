"""A plan the user lays out in steps, in their own words. Imported by capture.py only for a message that may hold one.

A plan says what comes after this step, so it is lost with the session unless it is recorded: "First the
importer. Then the search page. Last a README. Do the first one." One piece of work told in one sentence ("First run
the tests, then commit") is over with this turn and is left alone.
"""

import re

MIN_STEPS = 3
MAX_QUOTE = 1200  # characters

NAMED = r"(?:steps?|plan|road ?map|to ?-?do(?:s| list)?|order|phases?|milestones?|stages?|sequence|work ?plan)"
# "Steps:", "Here's the plan:", "Todo for this week:", "The order is:"
HEAD = re.compile(r"^(?:[^:.?!\n]{0,60}\b)?" + NAMED + r"\b[^:.?!\n]{0,40}?(?:\s*:|\s+(?:is|are)\s*:?|$)\s*", re.I)
NOT_AHEAD = re.compile(r"\b(?:reproduc\w+|repro|tried|took|taken|did|done|was|were|had|explain|example|wrong|old|error|fail(?:s|ed)?|"
                       r"alphabetical|sort|options?|so far|summar\w+)\b", re.I)
LEAD = r"^(?:(?:and|so|please|let'?s|we(?:'ll| will)?|i(?:'d like| want) you to) )?"
MARK = (r"(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|fourth|fifth|then|next|after(?:wards?| that| this)|finally|last(?:ly)?|"
        r"(?:step|phase|stage|milestone|part) (?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten))")
STEP = re.compile(LEAD + MARK + r"\b(?! (?:of all|again|time|week|month|year|night|but not least))[,:]?\s*(?P<what>.*)", re.I)
OPENS = re.compile(LEAD + r"(?:first(?:ly)?|(?:step|phase|stage|milestone|part) (?:1|one))\b", re.I)
# "Then it crashed", "Then I restarted", "Second, the button is still blue": what happened or is, not what to do.
TOLD = re.compile(r"^(?:(?:it|he|she|they|this|that)\b|(?:i|we|you)(?:'d| had| was| were)?\s+(?:\w+ed|went|got|ran|had|did|made|"
                  r"gave|took|saw|found|wrote|built|was|were|came|left|put|set)\b|(?:\w+ed|came|went|was|were|got) |thank|(?:the|my|your|this|that) [\w ]{1,30}? (?:is|are|was|were|has|does)\b)", re.I)
PARTS = re.compile(r",?\s+(?:and\s+)?then\s+|,\s+(?:and\s+)?(?:finally\s+|last(?:ly)?\s+)?|;\s+|\s*(?:\u2192|->)\s*", re.I)
MAYBE = re.compile(r"\b(?:first|step|phase|stage|milestone|part|" + NAMED + r")", re.I)


def _head(line):
    """The words of a line that names a plan, or None."""
    found = HEAD.match(line)
    return found if found and "?" not in line and not NOT_AHEAD.search(found.group()) else None


def _words(sentence):
    """The sentence without the line head that names the plan: "The steps: first trails.py" is "first trails.py"."""
    head = None if STEP.match(sentence) else _head(sentence)
    return sentence[head.end():] if head else sentence


def _marked(sentences):
    """The longest run of sentences that open with "First", "Then", "Phase 2", one other sentence allowed between two."""
    best, run, gap = [], [], []
    for sentence in sentences + [""]:
        words = _words(sentence)
        step = STEP.match(words)
        if step and not step["what"].strip():
            step = None
        if step and "?" not in sentence and not TOLD.match(step["what"]) and (run or OPENS.match(words)):
            run, gap = run + gap + [(sentence, True)], []
        elif run and not gap and sentence and "?" not in sentence:
            gap = [(sentence, False)]
        else:
            best = max(best, run, key=lambda rows: sum(marked for _sentence, marked in rows))
            run, gap = [], []
    return [sentence for sentence, _marked_ in best] if sum(marked for _sentence, marked in best) >= MIN_STEPS else []


def _listed(rows):
    """List items under a line that names a plan."""
    for at, (line, listed, _ruled) in enumerate(rows):
        if listed or not _head(line) or not line.rstrip().endswith(":"):
            continue
        items = []
        for sentence, inside, ruled in rows[at + 1:]:
            if not inside or ruled:
                break
            items.append(sentence)
        if len(items) >= MIN_STEPS and not any("?" in item for item in items):
            return [line] + items
    return []


def _in_a_row(sentences):
    """One sentence that names a plan and lists it: "The order is: schema, API, admin screen, tests." """
    for sentence in sentences:
        head = None if STEP.match(sentence) else _head(sentence)
        if head and re.search(r"(?::|\b(?:is|are))\s*$", head.group()):
            parts = [part for part in PARTS.split(sentence[head.end():]) if part and part.strip()]
            if len(parts) >= MIN_STEPS and all(len(part.split()) <= 12 for part in parts):
                return [sentence]
    return []


def plan(rows, text):
    """(the user's words for the whole plan, how many steps) or None. rows as capture.typed_rows gives them; text
    is the message they come from, and the words are one unbroken piece of it."""
    if not MAYBE.search(text):
        return None
    prose = [sentence.strip() for sentence, listed, _ruled in rows if not listed]
    found = _listed(rows)
    count = len(found) - 1
    if not found:
        found = _marked(prose)
        count = sum(1 for sentence in found if STEP.match(_words(sentence)))
    if not found:
        found = _in_a_row(prose)
        count = len([part for part in PARTS.split(found[0][_head(found[0]).end():]) if part.strip()]) if found else 0
    if not found:
        return None
    start = text.find(found[0])
    end = start
    for sentence in found:
        at = text.find(sentence, end)
        if at < 0 or start < 0:
            return None
        end = at + len(sentence)
    quote = " ".join(text[start:end].split())
    return (quote, count) if len(quote) <= MAX_QUOTE else None


# What says that a step goes, and words that add nothing to which one: "Skip the search part for now".
GOES = frozenset("""a an the and but so ok okay well then actually also just we i you us it its my our your is are was be can could will
would should let lets let's to of on in for from at with skip drop cut leave out remove forget cancel scrap scratch kill lose
postpone defer delay no not don't dont do doing need want build make write add never without nix ditch wait later until yet now today
tomorrow anymore more any longer all altogether entirely completely instead please step part thing bit whole feature page module
script file version one idea plan put off hold this that there after soon time being go goes going gone needed necessary required have has table scope""".split())
WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
SPLIT = re.compile(r"(?<=[.!?;:])\s+|,\s+(?:and\s+)?|;\s*|\s+(?:and\s+)?then\s+|\s*(?:\u2192|->)\s*|\s+(?=\d{1,2}[.)]\s)", re.I)
UNTIL = re.compile(r"[,;:.](?:\s|$)|\b(?:until|till|before|because|since|for now)\b", re.I)
TAIL = re.compile(r",| (?:which|that|with|by|using|so|where|for|from|without|including)\b|[.;:](?:\s|$)", re.I)


def _names(text):
    return {word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
            for word in WORD.findall(text.lower().replace("\u2019", "'")) if word not in GOES and "'" not in word}


def _heads(text):
    """What each step of a plan is called: "Then search.py, which finds a trail" is "search.py"."""
    heads = []
    for part in SPLIT.split(text):
        part = re.sub(r"^(?:[-*\u2022]|\d{1,2}[.)])\s+", "", (part or "").strip())
        if re.match(r"(?:which|that|with|by|who|where|what|how|so|ignoring|including)\b", part, re.I):
            continue
        step = STEP.match(part)
        part = TAIL.split(step["what"] if step else part, maxsplit=1)[0].strip(" .")
        if part and len(part.split()) <= 12:
            heads.append(part)
    return heads


def taken_back(record, rows_of):
    """{item id, or None for the objective: [(id of the later item, the step it takes out, its status)]}.

    A plan stays in the record as the user said it, and "skip the search" becomes an item of its own. Read apart, the plan
    still asks for the search. rows_of splits a text as capture.typed_rows does."""
    items = record.get("items") or []
    gone = {key for item in items for key in item.get("replaces") or []}
    later = [(at, item, _names(UNTIL.split(item["quote"], maxsplit=1)[0])) for at, item in enumerate(items)
             if item["status"] in ("rejected", "deferred") and item["id"] not in gone]
    later = [row for row in later if row[2] and len(row[2]) <= 4]
    if not later:
        return {}
    plans = [(-1, None, record["objective"]["text"], record["objective"]["quote"])]
    plans += [(at, item["id"], item["text"], item["quote"]) for at, item in enumerate(items)
              if item["status"] in ("commitment", "authorized", "draft") and item["id"] not in gone]
    out = {}
    for at, key, text, quote in plans:
        # A recorded quote is on one line, so its list items are found by the head and the number of parts.
        laid_out = plan(rows_of(quote), quote) or (_head(quote.partition(":")[0] + ":") and len(_heads(quote)) > MIN_STEPS)
        if not laid_out and (key is not None or len(_heads(text)) < MIN_STEPS):
            continue
        for after, item, names in later:
            if after <= at or " ".join(item["quote"].split()) in quote:
                continue
            for words in (quote, text):
                hits = [head for head in _heads(words) if names <= _names(head)]
                if len(hits) == 1:
                    out.setdefault(key, []).append((item["id"], hits[0], item["status"]))
                    break
    return out


# "Carry on where we left off and finish the rest of the plan."
GOING_ON = re.compile(r"\b(?:carry on|continue|go on|keep going|resume|pick up|left off|finish|rest of|remaining|next|plan|steps?|"
                      r"what'?s left|the others?|proceed)\b", re.I)


def reminder(found, record):
    """The line under the record for a message that goes on with a plan, or None."""
    quotes = {item["id"]: item["quote"] for item in record.get("items") or []}
    seen = {}
    for rows in found.values():
        for item_id, head, _status in rows:
            seen.setdefault(item_id, head)
    if not seen:
        return None
    return "rumbo: leave out of the plan: %s. To go on with the plan or finish it means without %s, until the user asks for %s by name." % (
        "; ".join("\"%s\" (%s, the user: \"%s\")" % (head[:60], item_id, " ".join(quotes[item_id].split())[:120])
                  for item_id, head in seen.items()),
        *(("it", "it") if len(seen) == 1 else ("them", "one")))


def note(rows):
    """What to add to the plan's own line."""
    return "".join(" (%s the step \"%s\": see %s)" % ("without, for now," if status == "deferred" else "WITHOUT",
                                                       head if len(head) <= 60 else head[:59] + "\u2026", item_id)
                   for item_id, head, status in rows)
