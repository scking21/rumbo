"""Which decisions of the record a new sentence turns around: "Let's use Redis after all" after "Never use Redis".

about() compares what two sentences are for or against. It suggests; the agent decides what the new one replaces.
"""
import re

NUMBERS = {word: str(n) for n, word in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"))}
VALUE = re.compile(r"^(?:[$\u20ac\u00a3]?\d[\d.,:]*(?:k|m|%|am|pm|st|nd|rd|th)?|v\d[\d.]*|(?:mon|tues|wednes|thurs|fri|satur|sun)day|tomorrow|today|"
                   r"tonight|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|"
                   r"nov(?:ember)?|dec(?:ember)?)$")
AGAINST = re.compile(r"\b(?:no|not|never|\w+n't|dont|wont|cant|cannot|without|avoid|stop|skip|drop|scrap|scratch|kill|cancel|remove|cut|omit|exclude|hide|disable|turn off|"
                     r"rule out|ruled out|forbidden|banned|hold off|postpone|park|shelve|defer|against|is out|are out|off the table|"
                     r"has to go|have to go|must go|leave out|as (?:it )?is|as they are|unchanged|untouched|alone)\b", re.I)
INSTEAD = re.compile(r"\b(?:instead of|rather than|in place of|and not|, not|no longer)\s+(.+)$", re.I)
# A sentence without a cue of its own that lifts or drops something, when the record holds what it is about.
LIFTS = re.compile(r"^(?:(?:ok(?:ay)?|actually|now),? )?(?:(?:we|you) can (?:now )?(?!see\b|tell\b|not\b)|no need (?:to|for)\b|(?:let'?s|we'?ll) \w"
                   r"|(?:please )?(?:add|bring back|enable|turn on|start|include|allow|show|do the)\b)|\b(?:is|are) (?:fine|ok(?:ay)?|allowed|welcome|back in)\b", re.I)
ALSO = re.compile(r"\b(?:too|also|as well|in addition|another|both)\b", re.I)
# The link words after which a sentence says where or when, not what.
FROM_TO = re.compile(r"\b(?:switch|move|change|go|migrate)\b.*?\bfrom\s+(.+?)\s+to\s+(.+)$", re.I)
# The link words that name a place, a form or a day: a decision has one of each. "For" can have several.
ONE_OF = re.compile(r"\s(?:in|at|to|on)\s", re.I)
LINK = re.compile(r"\s(?:for|in|on|at|to|by|with|from|of|during|until|till|per|before|after|as|when|unless|if|because)\s", re.I)
# Words that say that something is decided, not what.
EMPTY = frozenset("""a an the this that these those it its i we you they my our your us me is are be was were will would should could can may must
have has had do does did done go goes going let lets let's we'll i'll we're i'm i'd ok okay yes yep yeah sure fine please just now then so and or but not no
never always all any only use using add include keep keeping change changing touch make take pick choose send switch move set stay stays start starting show do switch
stick with want need like prefer actually after instead rather out off table again back everywhere throughout anymore longer more
dont don't doesn't isn't won't can't cannot shouldn't stop skip drop scrap scratch kill cancel remove cut omit exclude avoid rule ruled
hold postpone park shelve defer decided against from today to for in on at by of up here there first last still really everything anything
nothing too also well going forward ahead gone dead put leave allowed forbidden banned version alone every each""".split())


def _words(text):
    words = re.findall(r"[$\u20ac\u00a3]?[\w][\w.+#/'%:-]*", text.lower().replace("\u2019", "'"))
    out = []
    for word in words:
        word = NUMBERS.get(word.rstrip(".,:'"), word.rstrip(".,:'"))
        if word in EMPTY or not word:
            continue
        out.append(word if VALUE.match(word) or len(word) < 4 or word.endswith("ss") else re.sub(r"(?:'s|s)$", "", word))
    return out


def reading(text):
    """What a sentence is about: (against, what, where, values), or None when it says too little."""
    text = " ".join(text.split())
    if not text or len(text.split()) > 25:
        return None
    given_up, moved = INSTEAD.search(text), FROM_TO.search(text)
    kept = moved.group(2) if moved else text[:given_up.start()] if given_up else text
    given_up = moved or given_up
    link = None
    for match in LINK.finditer(kept):
        if [word for word in _words(kept[:match.start()]) if not VALUE.match(word)]:
            link = match
            break
    head, tail = (kept[:link.start()], kept[link.end():]) if link else (kept, "")
    head, tail = _words(head), _words(tail)
    return {"against": bool(AGAINST.search(kept)), "what": [w for w in head if not VALUE.match(w)],
            "one": bool(link and ONE_OF.fullmatch(link.group())), "where": {w for w in tail if not VALUE.match(w)}, "values": {w for w in head + tail if VALUE.match(w)},
            "given up": set(_words(given_up.group(1))) if given_up else set()}


def turns_around(new, old, sentence):
    """Whether the new reading reverses the old one or gives another answer to the same thing."""
    what, was = set(new["what"]), set(old["what"])
    if not was:
        return False
    if new["given up"] and not old["against"] and (was <= new["given up"] | what or new["given up"] <= was):
        return True
    if new["against"] != old["against"]:
        if new["one"] and old["one"] and new["where"] and old["where"] and not new["where"] & old["where"]:
            return False  # "Push the branch to origin" leaves "Never push to main" as it is
        return bool(what) and (was <= what | new["where"] or what <= was)
    if new["against"] or ALSO.search(sentence):
        return False
    if new["values"] and old["values"] and new["values"] != old["values"]:
        everything, before = what | new["where"], was | old["where"]
        return everything <= before or before <= everything
    if not what:
        return False
    if what == was:  # "Quote prices in euros", "Quote prices in dollars"
        return new["one"] and old["one"] and len(new["where"]) == len(old["where"]) == 1 and new["where"] != old["where"]
    if new["where"] and new["where"] == old["where"] and not what & was:
        return True
    # "British spelling", "American spelling": the same thing in another kind.
    return (len(new["what"]) == len(old["what"]) == 2 and new["what"][-1] == old["what"][-1] and new["where"] == old["where"])


def lifts(sentence, items):
    """about() for a sentence that no cue marks as a decision: it has to lift something in so many words, or begin
    with a word of the item it turns around ("Delete the raw data" after "Never delete raw data")."""
    hits = about(sentence, items)
    if not hits or LIFTS.search(sentence):
        return hits
    first = _words(re.sub(r"^(?:(?:ok(?:ay)?|actually|now|please),? )*", "", sentence, flags=re.I).split(" ")[0])
    known = {word for item in items if item["id"] in hits for word in _words(item.get("quote") or item.get("text") or "")}
    return hits if first and (first[0] in known or VALUE.match(first[0])) else []


def about(sentence, items):
    """Ids of the items the sentence may turn around, the latest first."""
    new = reading(sentence)
    if new is None:
        return []
    hits = []
    for item in reversed(items):
        for text in (item.get("quote") or "", item.get("text") or ""):
            old = reading(text)
            if old is None:
                continue
            if item.get("status") in ("rejected", "deferred"):
                old["against"] = True
            if turns_around(new, old, sentence):
                hits.append(item["id"])
                break
    return hits
