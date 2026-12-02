# Standalone source fragment installed inside the prior record.py before packaging.
# Question interpretation is deliberately explicit. Unknown attributes require review.

def _rx(expression):
    return re.compile(expression, re.I | re.X)


_SLOT_NUMBER = r"(?:\d+(?:[.,:/-]\d+)*|[½¼¾]|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|half|quarter|both|each|single|double|triple|a\s+dozen|a\s+pair|none|all|unlimited|no)"
_WEEKDAY = r"(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_PERIOD = r"(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|nights?|weeks?|fortnights?|months?|quarters?|years?|shifts?|overnight)"
_Q_CLOCK = _rx(r"\b(?:what|which|exact|specified|starting|start|end|departure|arrival|opening|closing)\s+(?:clock\s+)?time\b|\b(?:time[-\s]+of[-\s]+day|clock\s+(?:time|reading)|(?:what|which)\s+hour|how\s+(?:late|early))\b")
_Q_WEEKDAY = _rx(r"\b(?:weekday|day\s+of\s+(?:the\s+)?week)\b")
_Q_DATE = _rx(r"\b(?:what|which|on\s+what|calendar|specific|exact)\s+(?:calendar\s+)?date\b|\bdated\s+(?:for|on)\b")
_Q_DAY = _rx(r"\b(?:which|what)\s+(?:calendar\s+)?day\b")
_Q_DURATION = _rx(r"\b(?:how\s+long|duration|elapsed\s+time|length\s+of\s+time|for\s+(?:how\s+many|what\s+length)|how\s+much\s+time|(?:how\s+many|number\s+of)\s+" + _PERIOD + r")\b")
_Q_RATE = _rx(r"\b(?:how\s+often|how\s+frequently|(?:what|which|the)\s+(?:frequency|cadence|interval)|how\s+many\s+times\s+(?:a|per|each)|repeat\s+interval|recurrence)\b")
_Q_WHEN = _rx(r"\b(?:when|deadline|due\s+(?:by|on)|cut[-\s]?off)\b")
_Q_MONEY = _rx(r"\b(?:price|costs?|budget|fee|spend|spending|spent|charge|pay|paid|funding|fare|monetary|dollars?|euros?|pounds\s+sterling)\b")
_CLOCK = _rx(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b|\b\d{1,2}\s*(?:a\.?m\.?|p\.?m\.?)\b|\b(?:noon|midday|midnight|daybreak|dawn|sunrise|sunset|dusk)\b|\b(?:half|quarter)\s+(?:past|to|after|of)\s+(?:\d+|\w+)\b|\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+o['’]?clock\b|\b(?:[01]\d|2[0-3])[0-5]\d\s+(?:hours|hrs|UTC)\b")
_DAYPART = _rx(r"\b(?:morning|afternoon|evening|nightfall|lunchtime|bedtime|opening\s+time|closing\s+time)\b")
_WEEKDAY_VALUE = _rx(r"\b" + _WEEKDAY + r"s?\b")
_DATE_VALUE = _rx(r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/]\d{1,2}(?:[-/]\d{2,4})?|"+ _MONTH + r"\s+(?:the\s+)?\d{1,2}(?:st|nd|rd|th)?|\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH + r"|(?:first|last|second|third|fourth)\s+" + _WEEKDAY + r"\s+(?:of|in)\s+" + _MONTH + r")\b")
_RELATIVE_DAY = _rx(r"\b(?:today|tomorrow|yesterday|the\s+following\s+day|next\s+day|day\s+after\s+tomorrow)\b")
_RELATION = _rx(r"\b(?:before|after|upon|as\s+soon\s+as|immediately|right\s+away|never|once\s+(?:the|it|we|they)|by\s+the\s+end\s+of|at\s+(?:the\s+)?(?:start|end|close|opening)\s+of|when\s+\w+|until\s+\w+)\b")
_RATE = _rx(r"\b(?:daily|nightly|weekly|fortnightly|biweekly|monthly|quarterly|annually|yearly|hourly|never|continuously|every\s+(?:other\s+)?\w+|(?:each|per)\s+" + _PERIOD + r"|(?:once|twice|thrice|times)\s+(?:a|per|each|every)\s+\w+|on\s+" + _WEEKDAY + r"s|as\s+needed|on\s+demand|whenever)\b")
_MONEY = _rx(r"[$€£¥₹]\s*" + _SLOT_NUMBER + r"|\b(?:USD|CAD|AUD|NZD|EUR|GBP|JPY|CHF)\s*" + _SLOT_NUMBER + r"\b|\b" + _SLOT_NUMBER + r"[ -]*(?:USD|CAD|AUD|NZD|EUR|GBP|JPY|CHF|dollars?|cents?|euros?|pence|pennies|pounds(?:\s+sterling)?|yen|bucks)\b|\b(?:free|complimentary|no\s+(?:charge|cost|fee)|at\s+cost|unlimited\s+budget|no\s+spending\s+limit)\b")
_DURATION_VALUE = _rx(r"\b(?:" + _SLOT_NUMBER + r"|a|an|several|a\s+few|a\s+full)\s*(?:[-–]\s*)?"+ _PERIOD + r"\b|\b(?:overnight|all\s+(?:day|night|week)|from\s+.+?\s+(?:until|to)\s+.+)\b")
_DURATION_RELATIVE = _rx(r"\b(?:" + _SLOT_NUMBER + r"|a|an)\s*"+ _PERIOD + r"\s+(?:before|after|from\s+now|ago|later)\b|\b(?:within|in|by)\s+(?:" + _SLOT_NUMBER + r"|an?|the\s+next)\s+" + _PERIOD + r"\b")
_NONNUMERIC = {
    "color": (r"\b(?:colou?r|hue|shade)\b", r"\b(?:red|green|blue|yellow|purple|black|white|orange|brown|grey|gray|gold|silver|pink|teal|violet|magenta|cyan|indigo|navy|scarlet|ochre|ivory|maroon|cream|amber|beige|olive|cobalt|uncolou?red|natural|transparent)\b"),
    "format": (r"\b(?:file\s*(?:type|format)|what\s+format|which\s+format|extension)\b", r"\b(?:pdf|png|jpeg|jpg|svg|gif|webp|tiff?|csv|tsv|json|xlsx|docx|mp[34]|wav|plain\s+text|markdown|html|xml|zip)\b"),
    "owner": (r"\b(?:who|whose|which\s+(?:person|team)|who(?:m)?\s+to|assigned\s+to\s+whom)\b", r"\b(?:assigned\s+to|handled\s+by|owned\s+by|responsib(?:le|ility)\s+(?:is|for)|(?:owner|lead)\s+is|ask|contact|(?:I|we|she|he|they|[A-Z][a-z]+)\s+(?:will|owns?|handles?|leads?))\b"),
    "place": (r"\b(?:where|what\s+(?:location|address|venue)|which\s+(?:location|site|room|venue))\b", r"\b(?:in(?:side)?|at|outside|beside|behind|below|near|under|next\s+to)\s+(?!\d)(?:the\s+)?[a-z]+|\b(?:room|building|shelf|cabinet|hall|desk|floor|street|avenue)\s+\w+"),
}
_MEASURES = {
    "mass": (r"weigh(?:t|s)?|heavy|mass|kilograms?|grams?|pounds?|ounces?|milligrams?|kg|mg|lbs?", r"kg|g|mg|lbs?|oz|kilograms?|grams?|milligrams?|pounds?|ounces?|tonnes?"),
    "volume": (r"volume|capacity|lit(?:er|re)s?|millilit(?:er|re)s?|gallons?|cups?|fluid\s+ounces?", r"ml|cl|dl|l|lit(?:er|re)s?|millilit(?:er|re)s?|gallons?|cups?|pints?|quarts?|fluid\s+ounces?"),
    "length": (r"length|height|width|depth|distance|diameter|radius|circumference|wide|tall|far|deep|long|met(?:er|re)s?|inches|feet|centimet(?:er|re)s?", r"km|cm|mm|m|ft|inches|yards?|miles?|feet|foot|met(?:er|re)s?|millimet(?:er|re)s?|centimet(?:er|re)s?|kilomet(?:er|re)s?"),
    "temperature": (r"temperature|hot|cold|degrees?|celsius|fahrenheit", r"(?:°\s*)?[CFK]|celsius|fahrenheit|kelvin|degrees?(?:\s+[cf])?"),
    "percent": (r"percent(?:age)?|proportion|fraction", r"%|per\s*cent|percent(?:age)?"),
    "pressure": (r"pressure|pascals?|psi", r"Pa|kPa|MPa|bar|mbar|psi|pascals?|kilopascals?"),
    "voltage": (r"voltage|volts?|potential difference", r"V|mV|kV|volts?|millivolts?|kilovolts?"),
    "angle": (r"angle|inclination|tilt", r"°|degrees?|radians?"),
    "speed": (r"speed|fast|velocity", r"mph|kph|km/h|m/s|knots?|miles\s+per\s+hour"),
}
_PARAMS = {key: (_rx(r"\b(?:" + cue + r")\b"), _rx(r"(?<!\w)(?:" + _SLOT_NUMBER + r"|an?)\s*(?:-|–)?\s*(?:" + units + r")(?!\w)"))
           for key, (cue, units) in _MEASURES.items()}
_LABELS = {key: (_rx(question), _rx(answer)) for key, (question, answer) in _NONNUMERIC.items()}
_COUNT_QUERY = _rx(r"\b(?:how\s+many|number\s+of|count\s+of|quantity\s+of)\s+([a-z][a-z -]*?)(?=[?,.;]|\s+(?:am|is|are|do|does|did|can|could|would|were|will|shall|should|must|to|for|of|have|need|may|per|in|on|at|and)\b|$)")
_VALUE_WORD = _rx(r"(?<!\w)" + _SLOT_NUMBER + r"(?!\w)")
_GENERIC_QUERY = _rx(r"\b(?:what\s+(?:(?:did|have)\s+(?:I|we|you)\s+(?:decide|choose|select|approve|settle|reject)|was\s+(?:the|my|our)\s+decision)|(?:what|which)\s+(?:instruction|decision|choice)|what\s+should\s+(?:I|we)\s+do)\b")


def _count_evidence(question, quote):
    question_match = _COUNT_QUERY.search(question)
    if not question_match:
        return False
    words = re.findall(r"[a-z]+", question_match.group(1).casefold())
    if not words:
        return False
    head = words[-1]
    forms = {head}
    if head.endswith("ies"):
        forms.add(head[:-3] + "y")
    elif head.endswith("s"):
        forms.add(head[:-1])
    forms.update({"people": {"person", "people"}, "children": {"child", "children"}}.get(head, ()))
    noun = r"\b(?:" + "|".join(map(re.escape, sorted(forms))) + r")\b"
    # Bind a quantity to the counted object or an explicit count statement.
    for match in _VALUE_WORD.finditer(quote):
        before, after = quote[:match.start()], quote[match.end():]
        if re.match(r"^(?:[ -]+[a-z]+){0,2}[ -]+" + noun, after, re.I):
            return True
        if re.search(noun + r"\s*(?:(?:count|limit|total|allocation|cap|quantity)|(?:is|are|at|to|of|equals?|set|capped|limited)|[:=,\s])*$", before, re.I):
            return True
    if _VALUE_WORD.fullmatch(quote.strip(" .,!?")):
        return True
    return bool(re.search(r"\b(?:one|two|both|all|none|half|a\s+pair|a\s+dozen)\s+(?:each|apiece)\b", quote, re.I))


def _requested_slots(question):
    slots = set()
    if _Q_CLOCK.search(question):
        slots.add("clock")
    if _Q_WEEKDAY.search(question):
        slots.add("weekday")
    elif _Q_DATE.search(question) or re.search(r"\b(?:scheduled|delivery|due|departure|arrival|start|end) date\b", question, re.I):
        slots.add("date")
    elif _Q_DAY.search(question):
        slots.add("day")
    if _Q_RATE.search(question):
        slots.add("rate")
    if _Q_DURATION.search(question) and not ("rate" in slots and not re.search(r"\band\s+how\s+long\b", question, re.I)):
        slots.add("duration")
    if _Q_WHEN.search(question) and not slots.intersection({"clock", "date", "day", "weekday", "rate"}):
        slots.add("when")
    for key, (cue, _) in _PARAMS.items():
        if cue.search(question):
            # Bare "how long" defaults to elapsed time. An explicit length unit wins.
            if key == "length" and "duration" in slots:
                if re.search(r"\b(?:feet|inches|met(?:er|re)s?|yards?|miles?)\b", question, re.I):
                    slots.discard("duration")
                else:
                    continue
            slots.add(key)
    if _Q_MONEY.search(question) and (
            not slots or re.search(r"\b(?:how much|at what (?:price|cost)|what (?:price|cost|budget|fee)|which (?:price|fee)|how many (?:dollars|euros|pounds sterling))\b", question, re.I)):
        slots.add("money")
    if _COUNT_QUERY.search(question) and not slots.intersection({"duration", "money", "rate", *_PARAMS}):
        slots.add("count")
    for key, (cue, _) in _LABELS.items():
        if cue.search(question):
            # A "who/where" request can mention a budget, distance or time as its subject.
            if key in ("owner", "place") and not re.search(r"\band\b", question, re.I):
                slots = {key}
            else:
                slots.add(key)
    if not slots and re.search(r"\b(?:what|which|how|who|where|when|why|whose)\b", question, re.I) and not _GENERIC_QUERY.search(question):
        slots.add("unknown")
    return slots


def _explicit_named_value(question, quote):
    # A new attribute can still be answered by an explicit field/value statement.
    match = re.search(r"\b(?:which|what)\s+(?:(?:is|was|are|were)\s+)?(?:(?:the|our|my|approved|chosen)\s+)*([a-z][a-z -]*?)(?=[?,.]|$|\s+(?:of|for|on|in|at|did|do|does|is|was|were|shall|should|will|to|are|has|had)\b)", question, re.I)
    if not match:
        return False
    attribute = match.group(1).strip().split()[-1]
    if attribute in {"i", "we", "it", "you", "they", "that", "this", "details", "one", "thing"}:
        return False
    relation = re.search(r"\b" + re.escape(attribute) + r"\s*(?:[:=]|(?:is|was|equals|of)\s+|(?:set|fixed)\s+(?:at|to)\s+)([^.;!?]+)", quote, re.I)
    if not relation:
        return False
    value = relation.group(1).strip()
    return bool(value and not re.search(r"\b(?:unknown|pending|open|unspecified|unrecorded|unavailable|recorded|listed|documented|chosen later|to be)\b", value, re.I))


def _supports_slot(slot, question, quote):
    if slot in _PARAMS:
        return bool(_PARAMS[slot][1].search(quote))
    if slot in _LABELS:
        return bool(_LABELS[slot][1].search(quote))
    if slot == "count":
        return _count_evidence(question, quote)
    if slot == "unknown":
        return _explicit_named_value(question, quote)
    if slot == "date":
        return bool(_DATE_VALUE.search(quote) or _RELATIVE_DAY.search(quote))
    if slot == "weekday":
        return bool(_WEEKDAY_VALUE.search(quote))
    if slot == "day":
        return bool(_WEEKDAY_VALUE.search(quote) or _DATE_VALUE.search(quote) or _RELATIVE_DAY.search(quote))
    if slot == "clock":
        if _CLOCK.search(quote):
            return True
        if re.search(r"\b(?:clock|exact|precise|hour|minute)\b", question, re.I):
            return False
        return bool(_DAYPART.search(quote))
    if slot == "duration":
        for hit in _DURATION_VALUE.finditer(quote):
            if not any(rel.start() <= hit.start() and hit.end() <= rel.end() for rel in _DURATION_RELATIVE.finditer(quote)):
                return True
        return False
    if slot == "rate":
        return bool(_RATE.search(quote))
    if slot == "money":
        return bool(_MONEY.search(quote) or re.search(r"\b(?:free\s+of\s+charge|nothing\s+to\s+pay)\b", quote, re.I))
    if slot == "when":
        return any(pattern.search(quote) for pattern in (_CLOCK, _DAYPART, _WEEKDAY_VALUE, _DATE_VALUE, _RELATIVE_DAY, _RELATION, _DURATION_RELATIVE))
    return False


# Distinguish a start from an end, an item price from a delivery fee, and a total
# from a per-unit figure when an instruction explicitly gives conflicting facets.
_FACETS = (
    (_rx(r"\b(?:start(?:s|ing)?|open(?:s|ing)?|begin(?:s|ning)?|depart(?:s|ure)?|check[- ]in)\b"),
     _rx(r"\b(?:end(?:s|ing)?|clos(?:e|es|ing)|finish(?:es|ing)?|arriv(?:es?|al)|check[- ]out)\b")),
    (_rx(r"\b(?:total|altogether|overall|in\s+all)\b"),
     _rx(r"\b(?:each|apiece|per\s+(?:item|unit|person|piece|ticket)|unit\s+price)\b")),
    (_rx(r"\b(?:shipping|delivery|postage|freight)\b"),
     _rx(r"\b(?:purchase\s+price|item\s+price|base\s+price|excluding\s+shipping)\b")),
)


def _quote_for_question(question, quote):
    clauses = re.split(r"\s*(?:[;!?]|,(?!\d)|\.(?=\s)|\bbut\b|\bwhile\b|\bwhereas\b|\band\b)\s*", quote, flags=re.I)
    for first, second in _FACETS:
        for sought, other in ((first, second), (second, first)):
            if sought.search(question) and not other.search(question) and other.search(quote):
                matching = [clause for clause in clauses if sought.search(clause)]
                if matching:
                    return " ".join(matching)
                if not sought.search(quote):
                    return ""
    return quote


def _missing_requested_detail(question, quote):
    evidence = _quote_for_question(question, quote)
    return any(not _supports_slot(slot, question, evidence) for slot in _requested_slots(question))
