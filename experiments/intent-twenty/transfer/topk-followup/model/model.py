"""Parse a showcase request and pass its normalized meaning to lane 02's executor."""
from dataclasses import dataclass
from pathlib import Path
import re
import runpy


def _load_lane():
    source = Path("lanes/02_topk/experiment.py")
    for base in Path(__file__).resolve().parents:
        if (base / source).is_file():
            return runpy.run_path(str(base / source))
    root = Path("/workspace/rumbo-twenty/experiments/intent-twenty")
    return runpy.run_path(str(root / source))


_lane = _load_lane()
_execute = _lane["candidate"]
TRACKS = frozenset(_lane["TRACKS"])


class UnparsedRequest(ValueError):
    """The request does not establish one supported interpretation."""


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER_VALUES = {w: i for i, w in enumerate(ONES)}
for i, decade in enumerate(TENS, 2):
    NUMBER_VALUES[decade] = i * 10
    NUMBER_VALUES.update({f"{decade} {one}": i * 10 + j for j, one in enumerate(ONES[1:10], 1)})
NUMBER_WORD = re.compile(r"\b(?:" + "|".join(sorted(NUMBER_VALUES, key=len, reverse=True)) + r")\b")
MINIMUM = r"(?:at (?:the (?:very )?)?least|a (?:minimum|floor) of|minimum(?: is| of)?|no (?:fewer|less) than|not (?:fewer|less) than)"
UPPER = r"(?:up to|at most|a maximum of|maximum of|no more than|not more than|as many as|top|best|first|limit(?:ed)? to|cap(?:ped)? at|stop(?:ping)? (?:at|after)|no (?:higher|further) than)"
ROOM = r"(?:room|capacity|space|seats?|slots?|openings?)"
METRIC_WORDS = {
    "cost": r"\b(?:costs?|costly|prices?|cheap\w*|affordab\w*|expensive|inexpensive|pricier|priciest|economical|budget[- ]friendly|price tag|projected spend)\b",
    "impact": r"\b(?:impact(?:s|ful)?|effect(?:s|iveness)?|biggest difference|most benefit)\b",
    "reach": r"\b(?:reach(?:es|ing)?|audience|coverage|most (?:people|residents))\b",
}
LOW_DIRECTION = r"lowest|least|smallest|lower|low|ascending|narrowest|fewest|weakest|minimi[sz]e"
HIGH_DIRECTION = r"highest|most|greatest|largest|biggest|higher|high|descending|widest|broadest|strongest|maximi[sz]e"


def _normal_text(request):
    text = request.lower().replace("’", "'").replace("–", "-").replace("—", " - ")
    text = re.sub(r"(?<=\w)-(?=\w)", " ", text)
    text = re.sub(r"\b(?:a (?:pair|couple)(?: of)?|both of the)\b", "2", text)
    text = re.sub(r"\ba dozen\b", "12", text)
    return NUMBER_WORD.sub(lambda m: str(NUMBER_VALUES[m[0]]), text)


def _quantity(text, slots):
    # Count phrases outrank incidental mentions of the room or a later tie.
    minimums = set(re.findall(r"\b" + MINIMUM + r"\s+(\d+)\b", text))
    minimums.update(re.findall(r"\b(\d+)\s+(?:or more|at (?:a )?minimum|at least|is (?:the |my )?minimum)\b", text))
    maxima = set(re.findall(r"\b" + UPPER + r"\s+(\d+)\b", text))
    if minimums and maxima and minimums != maxima:
        raise UnparsedRequest("Both a floor and a different requested cutoff are specified")
    limits = minimums or maxima
    if not limits:
        # An "N seats in the room" statement describes external capacity. It
        # does not override a separately requested number of proposals.
        without_room = re.sub(r"\b(?:room (?:has|holds|fits)|capacity (?:is|of)|room for|there are)\s+\d+\b", "", text)
        # Singular 'one' can refer to a last-place item or a tie preference.
        without_pronouns = re.sub(r"\b(?:which|each|last|other|earlier|later|next|first|second|third|fourth|fifth) 1\b|\b1(?:'s| per)\b", "", without_room)
        limits = set(re.findall(r"\b\d+\b", without_pronouns))
        if not limits and re.search(r"(?:as many as (?:will fit|the room holds)|fill (?:all )?(?:the |available )?(?:room|seats|slots|openings))", text):
            limits = {str(slots)}
    if len(limits) != 1:
        raise UnparsedRequest("Missing or ambiguous proposal count")
    return int(next(iter(limits))), bool(minimums)


def _metric(text):
    fields = [name for name, pattern in METRIC_WORDS.items() if re.search(pattern, text)]
    if len(fields) != 1:
        raise UnparsedRequest("Missing ranking metric or more than one candidate metric")
    field = fields[0]
    # Rank direction should be adjacent to the ranking field. An "at least"
    # constraint or "first" submission can appear anywhere in the request.
    noun = METRIC_WORDS[field]
    high = re.search(r"\b(?:" + HIGH_DIRECTION + r")\s+(?:possible\s+|overall\s+)?" + noun, text)
    low = re.search(r"\b(?:" + LOW_DIRECTION + r")\s+(?:possible\s+|overall\s+)?" + noun, text)
    ascending = re.search(r"\b(?:ascending|(?:low(?:est)?|smallest) (?:to|before) (?:high(?:est)?|largest))\b", text)
    descending = re.search(r"\b(?:descending|(?:high(?:est)?|largest) (?:to|before) (?:low(?:est)?|smallest))\b", text)
    if field == "cost":
        # "Least expensive" and "most affordable" reverse the literal adjective.
        if re.search(r"\b(?:least expensive|inexpensive|cheap\w*|most affordable|budget friendly)\b", text):
            high, low = False, True
        elif re.search(r"\b(?:most expensive|priciest|pricier)\b", text):
            high, low = True, False
    if (high or descending) and (low or ascending):
        raise UnparsedRequest("Conflicting ranking directions")
    if high or descending:
        return field, True
    if low or ascending:
        return field, False
    # Domain convention for unqualified objectives such as "best on impact".
    return field, field != "cost"


def _global_cut(text, track):
    across = re.search(
        r"\b(?:across (?:all|the) (?:tracks?|board|pool)|(?:all|every|any|each) (?:of the )?tracks?|"
        r"(?:all|every) (?:the )?(?:proposals?|entries|submissions)|(?:whole|full|entire|overall|global) "
        r"(?:pool|field|table|list|group|rank\w*|shortlist|cut|top|set|batch)\b|regardless of track|track blind|"
        r"(?:rank|compare|consider|sort|screen|judge) every(?:one|thing)|(?:overall|globally)\b)", text)
    post = re.search(
        r"\b(?:no backfill|(?:do not|don't|without|never) (?:backfill|refill|replac\w*|fill (?:the |any )?gaps)|"
        r"leave (?:any |the )?(?:gaps?|vacancies|seats?|slots?|spots?) (?:empty|open|unfilled)|"
        r"(?:after|once) (?:that |the |this )?(?:initial |first )?(?:cut|shortlist|ranking)\b)", text)
    local_only = re.search(r"\b(?:within|from|consider only|restrict (?:it |consideration )?to|limited to) (?:the )?" + re.escape(track) + r"\b", text)
    staged = re.search(r"\b(?:then|afterwards?|afterward|only after that|from (?:that|this|the resulting) (?:list|shortlist|group))\b[^.!?]*?\b(?:keep|retain|drop|discard|remove|filter|strip out|cross off)\b", text)
    if staged and re.search(r"\b(?:cut|shortlist|top|first \d+|select|choose|pick|take)\b", text[:staged.start()]):
        return True
    if post and (across or not local_only):
        return True
    if not across or (across[0] == "overall" and local_only):
        return False
    # Sorting all entries and then taking the top N in one track still
    # counts N *within* that track. Cutting a shortlist first consumes N.
    if re.search(r"\b(?:rank|sort|order)\b", text[:across.end()]) and re.search(
        r"\bthen\b[^.]*\b(?:take|choose|select|pick)\b[^.]*\b" + re.escape(track) + r"\b",
        text[across.end():],
    ) and not re.search(r"\b(?:top|shortlist|cut|first \d+|up to \d+)\b", text[:across.end()]):
        return False
    return True


def _tie_policy(text):
    early = re.search(
        r"\b(?:(?:earli(?:er|est)|older|oldest) (?:entr\w*|submission\w*|proposal\w*|application\w*|received|filed|arrival\w*|timestamp|receipt)|first (?:in|arrival|submission|entr(?:y|ant)|application|received|submitted)|"
        r"(?:submitted|arriv\w*|received|applied|filed|came in|got (?:in|here|there)|sent in|turned in) (?:\w+ ){0,3}(?:first|earlier|earliest|soonest)|"
        r"(?:order (?:of|they were) (?:arrival|submission|received|submitted)|arrival order|submission order|first come|in first|submitted before (?:the )?(?:other|rest)|longest waiting))\b", text)
    late = re.search(
        r"\b(?:(?:later|latest|most recent|more recent|newest|newer) (?:entr\w*|submission\w*|proposal\w*|application\w*|received|filed|arrival\w*|timestamp|receipt)|last submitted|last (?:arrival|submission|entry (?:wins|first)|received)|"
        r"(?:submitted|arriv\w*|received|applied|filed|came in|got (?:in|here|there)|sent in|turned in) (?:\w+ ){0,3}(?:last|later|latest|most recently))\b", text)
    # 'Earlier' can describe a stage of selection. Require submission/tie
    # context so that a chronology word alone cannot split an equal-score group.
    tie_context = re.search(r"\b(?:ties?|tied|equal\w*|same|match\w*|level|submission\w*|entry|entr(?:ant|ies)|arriv\w*|received|filed|came in|sent in|applied|turned in)\b", text)
    early, late = bool(early and tie_context), bool(late and tie_context)
    group = bool(re.search(
        r"\b(?:(?:everyone|everybody|anyone else|anybody else) (?:tied|who|with|whose|at the cutoff)|all (?:those |who |the )?(?:tied|tying|matching|level)|"
        r"(?:whole|entire|full) (?:cutoff |tied |score )?(?:tie|group)|(?:bring|include|take|let|admit|keep|carry) (?:them all|those all|all of them)|(?:include|keep|take|admit) (?:any|every) (?:proposal|submission|entry) (?:tied|matching|level)|"
        r"(?:include|take|keep|admit|carry|accept|allow) (?:cutoff |boundary |all |any )?(?:ties|ties? at|those too)|"
        r"(?:keep|carry|take) (?:the )?tie(?:s|d (?:entries|group))? (?:together|intact)|(?:should |can )?come along too|(?:all|both) (?:go through|advance|get (?:in|a place)|make the cut)|(?:include|keep|admit|take) (?:any|every) (?:other )?(?:entry|proposal|submission) with the same|"
        r"(?:don't|do not|never) (?:split|separate) (?:a |the |any )?(?:tied?\b|ties\b))", text))
    if group and not re.search(r"\b(?:tie\w*|same|equal\w*|match\w*|cutoff|level|share\w*|boundary|dead heat)\b", text):
        group = False
    ask = bool(re.search(r"\b(?:ask|check with|consult) (?:me|us|first|before)|\b(?:flag|report|clarify) (?:any |the )?(?:tie|tied|draw)", text))
    rules = [name for name, active in (("all", group), ("early", early), ("late", late), ("ask", ask)) if active]
    if set(rules) == {"all", "ask"} and re.search(r"\b(?:fit|capacity|space|room|slots|seats)\b", text):
        return "all"
    if len(rules) > 1:
        raise UnparsedRequest("Conflicting cutoff tie instructions")
    if not rules and re.search(r"\b(?:break|decide|resolve|settle) (?:any |the )?ties? (?:by|using|with)|\btiebreaker (?:is|should be)", text):
        raise UnparsedRequest("Unsupported cutoff tiebreaker")
    return rules[0] if rules else "ask"


@dataclass(frozen=True)
class Intent:
    count: int
    minimum: bool
    track: str
    global_cut: bool
    field: str
    high: bool
    ties: str


def parse(case):
    text = _normal_text(case["request"])
    labels = TRACKS.union(r["track"].lower() for r in case["proposals"])
    tracks = [name for name in labels if re.search(r"\b" + re.escape(name) + r"\b", text)]
    if len(tracks) != 1:
        raise UnparsedRequest("Expected one target track")
    count, minimum = _quantity(text, case["slots"])
    field, high = _metric(text)
    return Intent(count, minimum, tracks[0], _global_cut(text, tracks[0]), field, high, _tie_policy(text))


def predict(case):
    parsed = parse(case)
    n = ("at least" if parsed.minimum else "up to") + f" {parsed.count}"
    field = ("highest" if parsed.high else "lowest") + " " + parsed.field
    if parsed.global_cut:
        instruction = f"Choose {n} proposals across all tracks by {field}. Then keep only the {parsed.track} track."
    else:
        instruction = f"From the {parsed.track} track, choose {n} proposals by {field}."
    tie_clause = {"all": " Include everyone tied at the cutoff.", "early": " Earlier submissions win ties.",
                  "late": " For tied scores, prefer the latest submission.", "ask": ""}
    return _execute({**case, "request": instruction + tie_clause[parsed.ties]})
