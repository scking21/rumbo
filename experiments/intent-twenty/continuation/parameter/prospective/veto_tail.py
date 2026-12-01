# This fragment follows the frozen parameter policy. Its recognizers define the
# feature vocabulary. Direct reporting is blocked only on positive evidence of
# an incompatible quantity or relation, in addition to v2's existing safeguards.
def _prior_detail_gap(question, quote):
    return bool((_TIME_QUESTION.search(question) and not _TIME_WORD.search(quote)) or
                (_AMOUNT_QUESTION.search(question) and not _AMOUNT_WORD.search(quote)))


def _main_evidence(quote):
    # An incidental relative clause can introduce its own subject and value.
    # Remove a parenthetical clause and preserve the text after its closing comma.
    quote = re.sub(r",\s*(?:which|who|whose|where)\b[^,.;!?]*,", " ", quote, flags=re.I)
    return re.sub(r",\s*(?:which|who|whose|where)\b[^.;!?]*", " ", quote, flags=re.I)


def _veto_relation(question, quote):
    rate = re.search(r"\b(?:per|an?|each)\s+(?:second|minute|hour|day|week|month|year)\b|[/]\s*(?:s|min|hr|h)\b",question,re.I)
    if rate and re.search(r"\b(?:rate|speed|velocity|how fast|how many)\b",question,re.I):
        numerator = _VALUE_WORD.search(quote)
        denominator = re.search(r"\b(?:per|an?|each|every|in)\s+(?:[a-z\d]+\s+)?(?:second|minute|hour|day|week|month|year)s?\b|/\s*(?:s|min|hr|h)\b|\b(?:rpm|mph|kph|knots)\b",quote,re.I)
        if numerator and not denominator:
            return True
    if re.search(r"\b(?:compass direction|which way|which direction|orientation)\b",question,re.I):
        if re.search(r"\b(?:near|beside|next to|upstream|downstream|under|above)\b",quote,re.I) and not re.search(r"\b(?:north|east|south|west|toward|away|clockwise|anticlockwise|counterclockwise|face|facing)\w*\b",quote,re.I):
            return True
    if re.search(r"\b(?:approve|authorize|authorise|sign off)\b",question,re.I):
        delegated = re.search(r"\b(?:can|may|will|must|shall|authorized to|authorised to|allowed to|will need to)\s+(?:approve|authorize|authorise|sign off)\b",quote,re.I)
        unresolved = re.search(r"\b(?:questions? about|ask|find out|check)\s+(?:who|whom)\b",quote,re.I)
        if re.search(r"\b(?:send|deliver|give|forward|recipient)\b",quote,re.I) and (unresolved or not delegated):
            return True
    return False


def _incompatible_slot(slot, question, quote):
    if _supports_slot(slot,question,quote):
        return False
    temporal = bool(_CLOCK.search(quote) or _DAYPART.search(quote) or _WEEKDAY_VALUE.search(quote) or
                    _DATE_VALUE.search(quote) or _RELATIVE_DAY.search(quote) or _RATE.search(quote) or _DURATION_VALUE.search(quote))
    if slot in ("clock","date","day","weekday"):
        return temporal
    if slot in ("duration","rate"):
        return bool(_CLOCK.search(quote) or _DATE_VALUE.search(quote) or _WEEKDAY_VALUE.search(quote))
    known_dimensions = {k for k,(_, pattern) in _PARAMS.items() if pattern.search(quote)}
    if slot in _PARAMS:
        explicit_unit = bool(re.search(r"\bin\s+[a-z]+(?:met(?:er|re)s?|grams?|lit(?:er|re)s?)\b",question,re.I))
        numeric_opaque = bool(re.search(r"\b" + _SLOT_NUMBER + r"\s+[a-z]+\s+of\b",quote,re.I))
        return bool(known_dimensions - {slot} or _MONEY.search(quote) or explicit_unit and numeric_opaque)
    if slot == "count":
        return bool(_MONEY.search(quote) or known_dimensions or re.search(r"\b(?:price|charge|spend|budget|in total|per piece|apiece)\b",quote,re.I) and _VALUE_WORD.search(quote))
    if slot == "money":
        return bool(known_dimensions or _COUNT_QUERY.search(question) and _VALUE_WORD.search(quote))
    return False


def _missing_requested_detail(question, quote):
    prior_gap = _prior_detail_gap(question,quote)
    slots = _requested_slots(question)
    evidence = _main_evidence(quote)
    if _veto_relation(question,evidence):
        return True
    if any(_incompatible_slot(slot,question,evidence) for slot in slots):
        return True
    return prior_gap
