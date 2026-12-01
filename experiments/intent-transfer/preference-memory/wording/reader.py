"""Fixed small cue reader. Inputs are dated user utterances and the offered layouts."""
import re

ASK = "ASK"
STANDING = re.compile(r"\b(?:from now on|going forward|as (?:my |the )?(?:new )?default|by default|always|keep using|every (?:new|future)|standing (?:choice|rule)|each time)\b", re.I)
ONE_OFF = re.compile(r"\b(?:this one only|just this once|this time only|for this (?:one|item|dashboard|mock-up) only|for today only)\b", re.I)
PAST = re.compile(r"\b(?:I (?:picked|chose|used|selected|liked)|last time|yesterday)\b", re.I)
DENY = re.compile(r"\b(?:do not|don't|never) (?:save|set|make|use|keep)|\b(?:drop|forget|withdraw|clear|remove) (?:my |the )?(?:standing |saved )?(?:choice|rule|default)", re.I)
TIME = re.compile(r"\b(through|until|starting|beginning|from) (\d{4}-\d{2}-\d{2})\b", re.I)


def mentions(words, options):
    pattern = r"\b(" + "|".join(re.escape(x) for x in options) + r")\b"
    canonical = {option.lower(): option for option in options}
    return [canonical[m.group().lower()] for m in re.finditer(pattern, words, flags=re.I)]


def read(events, probe):
    instructions = []
    raw_latest = ASK
    audit = []
    for event in events:
        words = event["words"]
        values = mentions(words, probe["options"])
        if values:
            raw_latest = values[-1]
        if DENY.search(words):
            # A negated proposal is not itself an instruction to save a new value.
            if re.search(r"\b(drop|forget|withdraw|clear|remove)\b", words, re.I):
                instructions.clear()
            audit.append("negative")
            continue
        if not values:
            audit.append("no explicit value")
            continue
        value = values[-1]
        bound = TIME.search(words)
        if bound:
            direction, date = bound.groups()
            if ((direction.lower() in ("until", "through") and probe["date"] <= date)
                    or (direction.lower() in ("starting", "beginning", "from") and probe["date"] >= date)):
                instructions.append(value)
            audit.append("dated")
        elif ONE_OFF.search(words):
            audit.append("one-off")
        elif STANDING.search(words):
            instructions.append(value)
            audit.append("standing")
        elif PAST.search(words):
            audit.append("past choice")
        else:
            audit.append("unrecognized")
    return {"latest_mention": raw_latest, "word_cues": instructions[-1] if instructions else ASK,
            "event_readings": audit}
