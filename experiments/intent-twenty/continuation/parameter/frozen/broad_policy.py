# Full v2 retrieval and provenance checks remain available. This permissive arm
# detects coarse answer families, but does not bind numerals or split time units.
_BROAD_TIME_Q = re.compile(r"\b(?:when|time|hours?|days?|date|cadence|frequency|often|duration|how long|deadline|weekday|interval)\b", re.I)
_BROAD_TIME_A = re.compile(r"\b(?:\d{1,2}:\d{2}|\d{1,2}\s*[ap]m|\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}/\d{1,2}|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|today|tomorrow|yesterday|daily|hourly|weekly|monthly|quarterly|annually|nightly|noon|midday|midnight|dawn|dusk|sunrise|sunset|morning|afternoon|evening|night|seconds?|minutes?|hours?|days?|weeks?|months?|years?|fortnights?|after|before|once|twice|every|immediately|upon|until|when|at opening|at closing|as needed|always|never|january|february|march|april|may|june|july|august|september|october|november|december)\b", re.I)
_BROAD_AMOUNT_Q = re.compile(r"\b(?:how (?:many|much|heavy|far|hot|cold|wide|tall|fast)|price|cost|budget|weight|amount|count|quantity|length|height|width|temperature|volume|percentage|fee|capacity|distance)\b", re.I)
_BROAD_AMOUNT_A = re.compile(r"\d|[$€£%]|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|couple|pair|half|quarter|hundred|thousand|all|none|both|each|free|unlimited|double|single|triple|no charge|nothing)\b", re.I)


def _missing_requested_detail(question, quote):
    if _BROAD_TIME_Q.search(question):
        return not _BROAD_TIME_A.search(quote)
    if _BROAD_AMOUNT_Q.search(question):
        return not _BROAD_AMOUNT_A.search(quote)
    return False
