"""Capture: lift decision-bearing sentences out of the user's typed prompt as proposals.

A proposal holds one exact sentence of the user's message, checked with the Stop gate's own
matcher (record._fold and record._quote_in over record._message_text of the prompt), so an
item recorded from it passes quote verification. The hook only suggests a status, scope and
the item a correction may change; the agent supplies the meaning when it records one with
`record.py add --from P<n> --text ...`. Unrecorded proposals lapse. Nothing here blocks.

Store: pending.json beside record.json (the record's directory already holds the user's
words and verified-quotes.json).
{"version": 1, "next": 13, "proposals": [Proposal], "dismissed": [fingerprint]}
Proposal: {"id", "quote", "kind", "status", "scope"?, "changes"?: [item id], "values"?: [str], "carried"?: true,
           "session": sha256(session_id)[:12], "at": ISO-8601 UTC, "state": "pending" |
           "recorded:<item id>" | "dismissed" | "lapsed"}
"""
import datetime
import hashlib
import itertools
import json
import os
import re
import stat
import sys


class _LazyPattern:
    """A regular expression compiled the first time it is used, like record.py's.

    Compiling all of this module's patterns took about half of the prompt hook's import of it,
    while one prompt reaches only some of them. After the first use, its methods are the compiled
    pattern's own; .pattern needs no compiling, so patterns built from others' sources stay lazy.
    """

    def __init__(self, pattern, flags=0):
        self.pattern = pattern
        self._flags = flags

    def __getattr__(self, name):
        compiled = re.compile(self.pattern, self._flags)
        for attr in ("search", "match", "fullmatch", "finditer", "findall", "sub", "subn", "split",
                     "flags", "groups", "groupindex", "scanner"):
            setattr(self, attr, getattr(compiled, attr))
        return getattr(compiled, name)


_lazy = _LazyPattern

PENDING_NAME = "pending.json"
MAX_PER_PROMPT = 3   # from a short prompt's prose; a long one adds one per 60 words up to MAX_FROM_PROSE
MAX_FROM_PROSE = 5
MAX_FROM_LIST = 15
MAX_SAID = 20        # listed by init from everything said before the record
ITEM_ID = _lazy(r"[A-Za-z][A-Za-z0-9._-]{0,31}")
MAX_DIALOG = 12
SHOWN = 3
MAX_CARRIED = 5      # shown to the next session from the ones before it
MAX_STORE = 40
MAX_DISMISSED = 200
LAPSE_DAYS = 14
READ_LIMIT = 8000

# Text the app writes into a prompt, not the user.
HOST_TEXT = ("[Request interrupted by user", "I hit my usage limit while you were working",
             "Something went wrong while you were working", "The dev server failed to start",
             "Please continue from where you left off", "[SYSTEM NOTIFICATION", "[Artifact comment",
             "This session is being continued from a previous conversation", "Stop hook feedback:",
             "Base directory for this skill:")
# Pasted text is usually another agent's or a vendor's words; a channel wake is machine text.
DROPPED_BLOCK = _lazy(r"<(pasted_content|wake)\b[^<>]*>.*?</\1>", re.S)
TRIPLE_QUOTED = _lazy(r"(\"\"\"|\'\'\').*?(?:\1|\Z)", re.S)
# From here to the end a forwarded mail speaks: two header lines, or a mail program's mark.
MAIL = _lazy(r"^[^\S\n]*(?:-{3,}[^\S\n]*(?:forwarded|original) message\b|begin forwarded message:|on [^\n]{6,80} wrote:[^\S\n]*$"
             r"|(?=(?:(?:from|to|cc|sent|date):[^\n]*\n){0,4}(?:subject:|(?:from|to|cc):[^\n]*@))"
             r"(?:(?:from|to|cc|sent|date|subject):[^\S\n]*\S[^\n]*(?:\n|\Z)){2,})", re.I | re.M)
# A line that hands over someone else's words: "Here is the reviewer's comment:", "Dana wrote:", "Email from Sam:".
_THEIR = r"(?:comments?|e-?mails?|mail|messages?|repl(?:y|ies)|reviews?|feedback|notes?|letter|response|transcript|post|answer|output)"
HANDS_OVER = _lazy(r"^(?!.*\b(?:my|our|i|we)\b)(?:.*\b(?!today|tomorrow|yesterday|let|it|that|here|what|there)\w+(?:'s|s')\s+(?:[\w-]+\s+){0,2}"
                   + _THEIR + r"|(?:.*\s)?" + _THEIR + r" (?:is |came )?(?:from|by) .{1,40}"
                   r"|(?:the )?(?:abstract|excerpt|passage|quote|text|section|paragraph) (?:of|from|in) .{1,40}"
                   r"|(?:the |this |an? )?(?:[\w-]+ )?(?:error|warning|output|log)(?: (?:message|text|output|says))?"
                   r"|(?!you\b)[\w.' -]{1,40} (?:wrote|said|says|replied|answered|commented|sent(?: me)?(?: this)?|asked)(?: (?:this|back|me|us|today|yesterday))?)"
                   r"\s*:$", re.I)
# The paragraph where the user speaks again after it.
OWN_AGAIN = _lazy(r"^(?:(?:so|ok(?:ay)?|anyway|now|but|and)\b[,.]?\s+)?(?:(?:can|could|would|will) you|please|let'?s|my (?:answer|take|view|reply)|"
                  r"i (?:want|think|agree|disagree|would|don'?t|do not|say)|i'?d|we (?:should|will|go|stick|keep|decided)|what do you|"
                  r"what should|how (?:should|do)|tell (?:them|him|her|me)|answer|reply|draft|write|summari[sz]e)\b", re.I)
ARGS_TAG = _lazy(r"</?command-args>")
REPLY_QUOTE = _lazy(r"^\s*(?:>|<!--\s*reply\b)")
FENCE = _lazy(r"^\s*```")
# A title's period does not end a sentence: "Dr. Okafor can't come" is one sentence, quoted whole.
SENTENCE_BREAK = _lazy(r"(?<=[.!?;])(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bProf\.)(?<!\bSt\.)"
                       r"(?<!\bvs\.)(?<!\be\.g\.)(?<!\bi\.e\.)\s+(?=\S)")

MONEY = _lazy(r"[$€£]\s?\d[\d,]*(?:\.\d+)?\s?(?:k|m|million|thousand)?\b", re.I)
CLOCK = _lazy(r"\b\d{1,2}(?::\d{2})?\s?(?:am|pm)\b|\b\d{1,2}:\d{2}\b|\b(?:noon|midnight)\b", re.I)
DATE = _lazy(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?\b"
                  r"|\b\d{4}-\d{2}-\d{2}\b|\b(?:next |this )?(?:monday|tuesday|wednesday|thursday|friday|saturday|"
                  r"sunday)\b|\btomorrow\b|\btonight\b|\bnext week\b|\bend of (?:today|the day|the week)\b", re.I)

# (kind, suggested status, pattern), in priority order: the first that matches names the sentence.
_CUES = [
    ("defer", "deferred", r"\b(?:not (?:yet|now)|(?:not|don'?t|do not)\b[^.?!]{0,40}\byet\b|hold off|(?<!ever )(?<!not have to )wait (?:for|until|on)|postpone|park (?:it|that|this)|"
                          r"later,? not now|note it for later|not for (?:now|this release))\b"),
    ("reject", "rejected", r"^(?:no[,.!]?\s+)?(?:please\s+)?(?:don'?t|dont|do not|never|stop|kill|drop|scratch|scrap|"
                           r"skip|cancel|rule out|forget)\b(?! (?:being|asking))"
                           r"|\b(?:ruled? out|won'?t do|no longer want|off the table|leave it as|just leave it|we'?re skipping|"
                           r"reverse (?:it|that|everything)|we should(?:n'?t| not) (?:use|add|ship|do|change|go|include|build|keep|make))\b|^no [\w-]+(?: [\w-]+)? (?:this|for|at|on)\b"),
    ("rule", "commitment", r"\b(?:from now on|going forward|always|every time|each time|whenever|by default|"
                           r"(?:is|are) forbidden|(?:is|are) not allowed|not allowed to|"
                           r"this goes for|any work i do|remember (?:this|that|to)|keep (?:\w+ ){0,2}(?:updated|current)|"
                           r"make sure|ensure|i mainly care|you need to|needs? to be|is fine to|are fine to|"
                           r"(?:is|are) separate|only bring me|not (?:my|our) \w+|(?:is|are) supposed to|should (?:be(?! (?:\w+ing|fixed|done|there|ready|ok|fine|easy|possible|able)\b)|always|never|use|stay)|"
                           r"(?:a |the )?(?:global |standing )?rule (?:to|that)|as a rule|"
                           # exact-copy and keep-working constraints, requirements and thresholds
                           r"exactly as|save (?:it |this |these |them )?exactly|verbatim|word for word|"
                           r"keep [\w`'-]+(?: [\w`'-]+){0,3} (?:working|unchanged|as an alias)|should also|"
                           r"if (?:we|it|they|you) (?:hit|reach|go over|exceed|pass))\b"),
    ("correct", "commitment", r"\b(?:actually|instead|rather than|after all|change (?:it|that|this|the \w+) to|"
                              r"make it|switch (?:\w+ ){0,3}(?:to|back)|move (?:it|that|the [\w-]+(?: [\w-]+)?) to|i meant|i want \w+ (?:hours|days|minutes)|not \w+ but|, not\b|"
                              r"round to|(?:is|are) back on|back on the table|change of plan)\b"),
    ("try", "authorized", r"^(?:let'?s|we'?ll|please)?\s*(?:try|compare|test out|explore|experiment)\b|\blet'?s try\b"
                          r"|\b(?:you can|you may|feel free to|go ahead and|you have (?:my |\w+ )?permission)\b"),
    ("prefer", "preference", r"\b(?:i(?:'d| would)? (?:like|love|prefer)|i'?m leaning|i'?d rather|we'?d rather|"
                             r"i want to|i don'?t want|i was thinking|(?:my partner|my wife|my husband|the board|our board|they) wants?)\b"),
    ("uncertain", "uncertain", r"\b(?:not sure|undecided|haven'?t decided|i'?ll think about it|tentative(?:ly)?|pencil (?:it |that |this )?in)\b"),
    # A bare request to the agent ("add a README", "fix it") is work, not a choice. A decision is
    # an assent, a first-person "let's / we'll", a choice or keep/leave verb, or an outward step.
    ("adopt", "commitment", r"^(?:(?:yes|yep|yeah|ok(?:ay)?|sure|fine|agreed|approved|confirmed?|done|correct)\b"
                            r"[,.!]*\s*)(?:let'?s |we'?ll |we will |i'?ll |please |just )?"
                            r"(?:go with|go ahead|do it|take it|use|pick|choose|book|keep|leave|add|include|start with|stack on|stick with|"
                            r"publish|post|send|land|merge|ship|tag|apply|approve|confirm|set it to|"
                            r"(?:fix|correct|land|merge|publish|post|send|start|apply) (?:it|them|both|all))\b"
                            r"|^(?:let'?s|we'?ll|we will|i'?ll|i will|we'?re going to)\s+(?:just\s+)?"
                            r"(?:go with|go ahead|do it|take it|use|pick|choose|book|keep|leave|add|include|start with|stack on|"
                            r"stick with|publish|post|send|land|merge|ship|tag|apply|approve|confirm|drop|skip|move|hold)\b"
                            r"|^(?:please\s+|just\s+)?(?:go with|go ahead|do it|take it|use(?! of\b)|pick(?! up\b)|choose|book|keep|leave|start with|"
                            r"stack on|stick with|settle on|opt for|approve|confirm|"
                            r"(?:publish|post|send|land|merge|ship|tag) (?:it|them|both|all))\b"
                            r"|^we (?:go with|stick (?:with|to)|stay (?:with|on))\b"
                            r"|^(?:yes|yep|yeah|approved|agreed|confirmed)\b"
                            r"|\b(?:we'?ve decided|decided to|we'?re going with|we'?re keeping|(?:we should|let'?s|we'?ll|i'?ll) go with)\b"),
]
CUES = [(kind, status, _lazy(pattern, re.I)) for kind, status, pattern in _CUES]

# Leaving, coming back and what the user will do about the session itself decide nothing about the work:
# "Let's leave it here for tonight", "okay, let's pick this up on Monday", "I'll keep you posted".
_BACK_AT = (r"(?:for |on |in )?(?:today|tonight|now|the (?:day|night|evening|week|weekend|morning)|tomorrow|later|"
            r"a (?:bit|while|minute|moment|few \w+)|(?:next |this )?(?:week|weekend|mon|tues|wednes|thurs|fri|satur|sun)(?:day)?)"
            r"(?: (?:morning|afternoon|evening|night|today|tonight))?")
SIGN_OFF = _lazy(
    r"^(?:(?:ok(?:ay)?|alright|right|great|good|thanks|thank you|good night|perfect|cool)\b[,.!]*\s*)*"
    r"(?:"
    # stop here, for now: the place ("here", "there") or the session, and a time
    r"(?:(?:let'?s|we'?ll|we can|i'?ll|i will)\s+)?(?:just\s+)?"
    r"(?:(?:leave|hold|stop|end|pause|park) (?:it |this |things )?(?:here|there)(?: " + _BACK_AT + r")?"
    r"|(?:pick|take) (?:it|this|that|things|[\w' -]{1,30}?)(?: back)? up(?: again)?(?: from (?:here|there))? " + _BACK_AT +
    r"|pick up [\w' -]{0,30}?" + _BACK_AT +
    r"|(?:continue|resume|carry on|wrap (?:it |this )?up)(?: (?:it|this|here|there))? " + _BACK_AT +
    r"|call it a (?:day|night))"
    # what the user does meanwhile
    r"|(?:i'?ll|i will|i'?m going to)\s+(?:(?:be|come|check|report) back|(?:take a|have a) look|"
    r"keep (?:reading|looking|you posted|you updated|an eye|thinking|watching|digging)|let you (?:know|get)|leave you|"
    r"send (?:you|it over|them over)|get back|look (?:at|into|over))\b[^,;]*?"
    r")(?=[.!,;]|\s*$)", re.I)

# Short instructions that settle something without a cue word above: "Postgres it is", "No Redis",
# "Set VERSION to 2.3.2", "Slip the release to the 22nd", "Option B".
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|"
          r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b")
_WHEN = r"(?:next |this )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|tonight|week|month)\b|" + _MONTH
_VALUE = r"(?:the )?(?:[$\u20ac\u00a3v]?\d|" + _WHEN + r"|(?:one|two|three|four|five|six|seven|eight|nine|ten|zero|none)\b)"
_NOT_A_CHOICE = (r"(?:foreground|luck|problems?|idea|worries|rush|hurry|need|thanks|thank|way|issues?|news|results?|output|joy|good|"
                 r"answer|response|reply|sign|clue|doubt|matter|wonder|big deal|pressure|errors?|warnings?|crash(?:es)?|"
                 r"fail(?:ures?|ed|ing)?|tests? (?:ran|run|failed)|one|more questions?|further questions?|questions?|"
                 r"changes?|difference|comment|kidding|longer|sweat|harm|dice|signal|more|new|extra)")
# "Mapbox is out", "Two decimals everywhere", "The old API stays": a statement without an order in it. What went wrong
# or came out has the same shape ("Errors everywhere", "The release is out"), so those words are left alone.
_TROUBLE = (r"(?:errors?|warnings?|typos?|bugs?|crash(?:es)?|failures?|mistakes?|problems?|issues?|duplicates?|squiggles?|conflicts?|"
            r"leaks?|exceptions?|differences?|gaps?|values|null|nan|blank|empty|random|red|dead|broken|missing|trailing|stray|wrong|nothing|everything|something|none)")
_SAYS = (r"(?:is|are|was|were|has|have|had|there|i|it|we|you|they|he|she|this|that|see|got|get|still|shows?|fails?|failed|"
         r"changed|happened|found|" + _TROUBLE + r")")
_VERBLESS = r"(?!(?:[\w'-]+ )*" + _SAYS + r"\b)"
_CAME_OUT = (r"(?!(?:the|a|an|my|your|his|her)\b|[\w ]+ and )(?!(?:(?:our) )?(?:(?:new|latest|next|first|last) )?(?:releases?|versions?|updates?|results?|papers?|news|"
             r"builds?|servers?|power|internet|lights?|network|battery|phone|laptop|data|files?|reports?|book|scores?)\b)"
             r"(?!(?:it|he|she|they|that|this|time|everyone|everybody|nobody|someone|i|we|you)\b)")
_NUM = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|\d{1,4})"
# What something has to be or do, and not what it did or probably does ("it should be fixed now").
_NEEDS = (r"(?:should(?:n'?t| not)?|must(?:n'?t| not)?|(?:has|have|needs?) to) "
          r"(?!have (?:\w+ed|been|caught|done|gone)\b|do with\b|be (?:down|up|late|in use|somewhere|something|some|broken|wrong|because|that|a bug|stuck)\b|"
          r"(?:call|go|leave|update|open|come|talk|sleep|eat|pass|restart)\b|(?:be |get )?(?:fix|work|load|restart|see)\w*\b(?! (?:on|in|with|without|off|offline|under|at)\b)|be (?:done|there|ready|ok|fine|easy|possible)\b)\w")
_SHORT = [
    ("rule", "commitment", r"^(?:please\s+)?(?:(?:ask|check with|show|tell|warn)(?: me)?|test|run|wait)\b.* before (?:you|anything|\w+ing)\b"
                           r"|^(?:please\s+)?only .* (?:when|if|after) i\b|^(?:please\s+)?tell me (?:when|if) .* instead of\b"
                           r"|^(?!(?:i|we|you|that|he|she|they|there|my|his|her)\b)(?!.*(?:\b(?:now|again)[.!]?$|\bbut (?!not\b|only\b)|\bthat'?s (?:the|a) (?:bug|problem|issue)))(?:[\w'-]+ ){1,4}?" + _NEEDS),
    ("constraint", "commitment", r"^(?:please\s+)?treat .{1,40} as \w|^(?:please\s+)?assume (?:\d+|every\w*|all|no|the|a|that)\b"
                                 r"|^(?:please\s+)?(?:count|round) .{1,30}\b(?:once|twice|up|down)\b|^round (?:up|down)\b"
                                 r"|^(?:the|every|each|all) [\w-]+ needs? (?:a|an|at least|\d)\b(?! (?:restart|fix|look|rewrite|reboot|while|moment|minute|second)\b)"),
    ("reject", "rejected", r"^let'?s not \w|^(?:i|we) (?:don'?t|do not) (?:need|care about) (?!to\b|it\b|that\b|this\b|you\b|help\b|any help\b)\w"
                           r"|^i'?m not interested in \w|^we(?:'?re| are) not (?:doing|supporting|using|adding|building|including|offering) \w"
                           r"|^(?:(?:good|great|nice|ok(?:ay)?|fine|perfect|yes)[,.]? (?:but )?)?without (?!that\b|it\b|this\b|a doubt\b|doubt\b|question\b)(?!.*\b(?:it|they|we|i|nothing|everything) \w)\w[^,]*(?:, please)?[.!]?$"
                           r"|^we (?:go live|ship|launch|release|start|publish) without \w"),
    ("reject", "rejected", r"^(?:no|zero)(?: more| new| extra)? (?!" + _NOT_A_CHOICE + r"\b)[\w+#.`'-]+(?: (?!(?:is|are|was|were|has|"
                           r"have|had|found|yet|left|either|here|there|again|this|that|in|from|when|since|on|\w+(?<!shar)(?<!unus)ed)\b)[\w+#`'-]+){0,2}[.!]?$"
                           r"|^" + _CAME_OUT + r"[\w+#./`' -]{2,40}? (?:is|are) out(?:[.!]?$|, (?:use|we|so|go|stick|keep)\b)"
                           r"|^(?:the|that) [\w+#./`' -]{0,30}?\b(?:option|idea|approach|plan|version|route) is out\b"
                           r"|^(?!(?:it|that|this|nothing|everything)\b)[\w+#./`' -]{2,40}? (?:is|are) off the table\b"
                           r"|^(?:the|those|these) (?!(?:kids?|children|team|people|guys|girls|boys|others?|rest|guests?)\b)[\w+#./`' -]{2,30}? can go(?:[.!]?$|, )"
                           r"|^[\w+#./-]+ is (?:dead|gone), "
                           r"|^(?:the|our|my|that) (?!" + _TROUBLE + r"\b)[\w' -]{2,30}? (?:has to go|have to go|must go)[.!]?$"
                           r"|(?:^|, (?:and |but )?)(?:please )?leave (?!(?:it|that|this|me|us)\b)[\w' -]{2,40}? out(?: of (?:it|this|that|the [\w-]+))?(?: for now)?[.!]?$"
                           r"|\b(?:is|are|'?re) out unless\b|\bdecided (?:against|not to)\b"
                           r"|^(?:cut|remove|exclude|omit|leave|take) .{1,40}? (?:from|out of) (?:v?\d|the (?:first|mvp|release|scope|plan|app)\b)"),
    # An order for the work, a way back, a pick, and the same rule for something else.
    ("rule", "commitment", r"^(?:please\s+)?(?:let'?s\s+)?(?:begin with (?=[^,?]{1,50}, then )|(?:do|write|build|finish|ship|fix) (?=.* first\b))(?!it\b|that\b|this\b|your\b)[^,?]{1,50}?(?: first)?(?:,? (?:and )?then |,? and )\w"
                           r"|^(?!(?:at|the|i|it|that|this|he|she|we|they|you|first)\b)(?!.*\byour\b)[\w' -]{2,30} first, (?:then |and then )?(?!(?:it|i|he|she|they|we|you|nothing|there)\b)(?!.*\bi'll\b)[\w' -]{2,40}[.!]?$"
                           r"|^(?:please\s+)?(?:write|put|finish|build|do|ship|fix|make) (?!it\b|that\b|this\b)[^,?]{2,40}? before (?:the|you|any|we)\b(?! (?:meeting|call|weekend|end)\b)"
                           r"|^(?!(?:we|i|you|they|he|she|it|that|this|the)\b)[\w' -]{2,30} (?:come|comes|go|goes) (?:before|after) (?:the |any )?(?!a\b|an\b|lunch\b)[\w-]+(?: [\w-]+)?[.!]?$"
                           r"|^(?:the )?same (?:(?:rule )?(?:goes|applies) (?:for|to)|rule (?:for|to)) \w"),
    ("adopt", "commitment", r"^(?:please\s+)?(?!.* and (?:look|check|tell|see|show|try|read|run|open|do)\b)(?:go back|revert|switch back|roll back) to (?:the|my|our|using) (?!(?:start|end|top|beginning|bottom|page|file|(?:last|first) (?:error|step|line|page|message))\b)\w"
                            r"|^(?:please\s+)?(?:bring back|restore) (?:the|my|our) (?!(?:results?|page|file|window|tab|backup|database|session|server)\b)\w|^undo the [\w-]+(?: [\w-]+)?(?: and|,)(?: but)? (?:keep|leave|use|go)\b"
                            r"|^i(?:'d| would) (?:go (?:with|for)|take|pick|choose|keep) (?:(?:the|option|number|both)\b|an? (?!(?:look|break|walk|nap|guess|second|minute|moment|step|chance|eye)\b))"
                            r"|^(?:please\s+)?(?:write|phrase|word) (?!it\b)[\w' -]{2,30} in (?:the )?(?:first|third|second|past|present|active|passive|plain)\b"
                            r"|, (?:use|go with|keep) (?:that|it|the old one)[.!]?$|^not (?:that|this) one, the \w"
                            r"|^i want the (?:[\w-]+ ){1,2}(?:version|layout|one|option|design|title|format|style)[.!]?$"
                            r"|^stick (?:to|with) (?:the|our|my) \w"),
    ("defer", "deferred", r"^(?:please\s+)?(?:park|shelve|table|push back|hold) .{1,40}? (?:until|till|for (?:now|later|v?\d))\b"),
    ("adopt", "commitment", r"^(?!(?:here|there|so|as|that|this|what|how|where|who|it)\b)[\w+#./` -]{1,40}? it is[.!]?$"
                            r"|^(?:option|choice|plan|approach|number|version)\s+(?:[a-e]|\d{1,2})(?:,? please)?[.!]?$"
                            r"|^[\w+#.`-]+ over [\w+#.`-]+[.!]?$(?<!over here)(?<!over there)(?<!over it)(?<!over now)"
                            r"|^(?:name|call) (?:it|this|that|them|the [\w-]+(?: [\w-]+)?) "
                            r"(?!(?:a|an|the|when|if|back|again|once|later|out|off|for|in|on|to|before|after|with)\b)[\w.`'\"/-]+[.!]?$"
                            r"|^we'?re (?:on|using|targeting|staying (?:on|with)|sticking (?:to|with)) "
                            r"(?!(?:it|track|time|schedule|page|the same|hold|our|a|to)\b)[\w`]"),
    ("constraint", "commitment",
     r"^(?:max(?:imum)?|min(?:imum)?|at most|at least|up to|no more than)(?: of)? " + _VALUE +
     r"|^(?:please\s+)?(?:set|bump|raise|lower|cut|increase|decrease|reduce|cap|limit|slip|push|move|delay|change|bring|shift|"
     r"pin|upgrade|downgrade)\b[^?]{1,60}? (?:to|at|from \S+ to) " + _VALUE +
     r"|^(?:please\s+)?(?:target|pin|require|support)\b[^?]{0,30}? v?\d"
     r"|^(?:please\s+)?(?:rank|order|sort|group|weight) (?:[\w-]+ ){0,3}by \w"
     r"|^only (?!.*\b(?:is|are|was|were|has|have|left|fails?|failed|passed|passes|one|changed|ran|works?|worked|crashed|broke|shows?)\b)\w"
     r"|^[\w+#.-]+(?: [\w+#.-]+)? only\b"
     r"|^" + _VERBLESS + r"[\w'/-]+(?: [\w'/-]+){1,4} (?:everywhere|throughout|across the board)\b(?! in\b)"
     r"|^" + _VERBLESS + r"[\w'/-]+(?: [\w'/-]+){0,2} in (?:all (?:the |our )?[\w-]+|(?:[\w-]+ )?(?:style|format|case|units|euros|dollars|"
     r"english|british english|american english|utc))[.!]?$"
     r"|^(?:one|a single|two|three) " + _VERBLESS + r"[\w-]+(?: [\w-]+)? per (?!run\b|second\b|minute\b|hour\b)[\w-]+(?: [\w-]+)?[.!]?$"
     r"|^" + _NUM + r" " + _VERBLESS + r"(?!(?:of|tests?|files?|people|users?)\b)(?:[\w-]+ ){1,3}(?:at most|at least|max(?:imum)?|min(?:imum)?|tops)[.!]?$"
     r"|^(?:the|our|my) [\w' -]{2,30}? (?:wins|stays? (?:as (?:is|it is)|in|out|put|unchanged|untouched))(?:[.!]?$|, )"
     r"|^(?!(?:it|he|she|this|that)\b)[\w' -]{2,30}? stays? (?:as (?:is|it is)|put|unchanged|untouched|private|local|in the (?:repo|project|plan|scope))(?:[.!]?$|, )"
     r"|^(?!(?:i|it|we|you|he|she|that|there)\b)[^,]*, (?:and )?(?:" + _NUM + r") [\w-]+(?: [\w-]+)? (?:at most|max(?:imum)?|tops|or (?:less|fewer|shorter))\b"
     r"|^(?:the )?same (?!" + _TROUBLE + r"\b|(?:result|output|thing|story|answer|behaviou?r|number|value|count|place|day|time)s?\b)[\w-]+(?: [\w-]+)? as (?!before\b|yesterday\b|last\b)\w"
     r"|^[\w' -]{2,40}, (?:don'?t|do not|never|no) \w"),
]
SHORT = [(kind, status, _lazy(pattern, re.I)) for kind, status, pattern in _SHORT]
SHORT_WORDS = 14
REPORT = _lazy(r"^no (?:\w+ )?" + _NOT_A_CHOICE + r"\b|^only .*\b(?:changed|ran|works?|worked|crashed|broke|"
               r"fails?|failed|pass(?:es|ed)|left|shows?|showed)\b", re.I)
CONSTRAINT = _lazy(r"\b(?:budget|must|has to|have to|cap|no more than|at most|deadline|by end|by \w+day|only|"
                        r"exactly|defaults? to|round|no exceptions|limit|firm|can'?t|cannot|go over|stays?)\b", re.I)
# A dated instruction ("check next wednesday at 9am") commits to a time even without a constraint word.
DATED_ORDER = _lazy(r"^(?:please\s+)?(?:check|call|email|send|ship|publish|release|start|finish|meet|book|remind me|"
                         r"follow up|review|tag|launch|merge|deploy|land)\b", re.I)
GOAL = _lazy(r"^(?:(?:the |my |our )?(?:goal|objective)(?: for (?:today|this session|this week))?\s*(?::|is)|"
                  r"success is)\b", re.I)
QUESTION = _lazy(r"\?\s*$|^(?:what|how|why|who|whose)\b|^(?:where|when|which)\s+(?:is|are|do|does|did|can|"
                      r"should|will|would)\b|^(?!do (?:the|my|our|that|this) [^?]{1,50} first(?:,| and\b))"
                      r"(?:is|are|do|does|did|can|could|would|should|will|has|have)\s+"
                      r"(?:i|you|we|they|it|he|she|this|that|there|the|my|our)\b", re.I)
# The agent's question offers the user a choice (not a request to act, like "can you click Sign in?").
CHOICE_QUESTION = _lazy(r"\b(?:which|or|prefer|should (?:we|i|it|the|this)|do you want|would you like|"
                             r"what (?:should|would)|go with|keep)\b", re.I)
ACTION_REQUEST = _lazy(r"^(?:can|could|would|will) you\b|\b(?:can|could) you (?:click|sign|log|open|check|run|"
                            r"send|approve|re-?verify|finish)\b", re.I)
CONTINUE = _lazy(r"^(?:(?:no|ok(?:ay)?|yes)[,.!]?\s+)?(?:please\s+)?"
                      r"(?:(?P<resume>continue|keep going|go on|try again|finish it|resume|carry on)"
                      r"|thanks?|thank you|that'?s it)\b", re.I)
# A bare continuation carries no decision. Preserve an explicit boundary in
# the same sentence, never as permission to carry out the requested work.
RESUME_LIMIT = _lazy(r"\b(?:only|without|do not|don['’]?t|never|in the background|offline|until)\b", re.I)
# Match a complete instruction about running work. "Keep" also expresses
# ordinary adoption, and a visual element can belong in the background.
WORK_MODE = _lazy(
    r"\b(?:please\s+)?(?:(?:keep\s+(?:this|that|the)\s+(?:task|work|job|check|checks|review)(?:\s+running)?"
    r"|let\s+(?:this|that|the)\s+(?:task|work|job|check|checks|review)\s+run)\s+in\s+the\s+background"
    r"|no\s+foreground\s+(?:checks?|ui|actions?))\b", re.I)
# The mode must be explicit. Within it, recognize the shape of a restriction,
# not a list of permitted actions. Each coordinated part must stay negative.
PROHIBITION = r"(?:do\s+not|don['’]t|never)\s+"
LIMIT_PREFIX = _lazy(r"(?:[,;:–—]\s*|-\s+)?(?:(?P<without>without)\s+|(?:(?:and|but)\s+)?"
                          + PROHIBITION + r")", re.I)
# A second imperative needs its own negative marker. Never infer one after "and".
LIMIT_JOIN = _lazy(r"(?<=\w)(?:,\s*|\s+)(?=(?:and|but)\s+" + PROHIBITION + r")", re.I)
LIMIT_NOUN = _lazy(r"(?:(?:a|an|any|the)\s+)?(?:windows?|tabs?|ui|messages?|notifications?|calls?|foreground checks?)", re.I)
LIMIT_BREAK = _lazy(r"\b(?:if|unless|except|until|when|then|but|instead|otherwise|not|never|no|without|"
                         r"may|might|can|cannot|could|should|would|will|must|please|you|we|they|i|and|or)\b", re.I)


def _work_clause(text):
    prefix = LIMIT_PREFIX.match(text)
    if not prefix:
        return False
    # "Without" governs a list of gerunds. After "do not", a comma
    # or "and" could introduce an independent positive instruction.
    separator = r",?\s+(?:and|or)\s+|,\s*" if prefix["without"] else r"\s+or\s+"
    for index, part in enumerate(re.split(separator, text[prefix.end():], flags=re.I)):
        if prefix["without"]:
            if index:
                part = re.sub(r"^without\s+", "", part, flags=re.I)
            if LIMIT_NOUN.fullmatch(part):
                continue
            if not re.match(r"[a-z][a-z-]+ing\b", part, re.I):
                return False
        elif not re.match(r"[a-z][a-z-]*\b", part, re.I):
            return False
        if LIMIT_BREAK.search(part) or not re.fullmatch(r"[\w-]+(?:[ ./][\w-]+)*", part):
            return False
    return True


LEAD_IN = _lazy(r"^(?:oh,? )?(?:and |plus,? )?also,? (?=\S)"
                r"|^(?:no,? )?(?:i )?(?:disagree|don'?t agree|do not agree)[,;:] (?=\S)|^no, (?=(?:keep|use|leave|go with|make) (?!your\b|sure\b|going\b))|^(?:neither(?: of (?:those|them))?|wrong|not that one), (?=\S)|^and (?=\S)", re.I)  # "Also never deploy on Fridays."
# House style said as a fact: "I use plain functions with assert", "Tests live next to the code in this repo". The user
# tells how they always do it, mostly in answer to work that did it another way.
_HABIT = (r"(?:use|write|name|put|keep(?! \w+ing)|call|prefer|format|spell|sort|end|commit|indent|quote|cite|number|label|group|"
          r"document|test|wrap|capitali[sz]e|abbreviate|link|log|store|round|read)")
_OURS = r"in (?:this|our|my) (?:project|repo(?:sitory)?|code ?base|code|team|company|house|files|docs?|decks?|notes?|reports?|tests?|scripts?)"
_TROUBLED = (r"(?:fail\w*|broke\w*|lost|down|missing|slow|wrong|empty|stuck|gone|late|dead|crash\w*|error(?:s|ed)? (?:out|when)|bug\w*|twice|"
             r"yesterday|today|already|now|still|every day|there (?:is|are|was|were)|was|were|did|got|had|\w+ing (?:to|that|when)|i think|maybe|"
             r"probably|about (?:\d|half|a)\w*|(?:minutes?|hours?|gigabytes?|gb|mb))")
_NOT_A_HABIT = (r"(?!(?:it|that|this|these|those|the|a|an|to|them|him|her|you|both|one|two|three|four|five|six|about|around|from|for|on|at|"
                r"over|half|\d+)\b)")
# How things are laid out: "are one line", "start with", "go at the top", "live next to". "Our reports are late" is news.
_LAID_OUT = (r"(?:(?:is|are) (?:always |all )?(?:in(?! the\b| a\b)|a|an|one|written|named|sorted|plain|singular|plural|short|lower ?case|upper ?case|(?-i:[A-Z]{3,}))\b"
             r"|(?:have|has|get|gets) (?:a|an|one|no|two|three|their)\b|(?:start|end|open|close|begin)s? with\b"
             r"|(?:go|goe|live|sit|stay|come)s? (?:in|at the|under|next to|beside|before|after|first|last|with)\b|uses? (?!it\b|the\b)\w+"
             r"|follows? \w+|returns? (?:early|a|an)\b)")
# A bare habit may be news ("We log in with Google"). It is proposed when it answers the agent's work: "You used feet,
# I write in meters". Alone it is only quoted for the agent to judge.
HABIT = _lazy(r"^(?![^?]*\b" + _TROUBLED + r"\b)(?:[^?]{0,120}[,:;]\s+|for [\w -]{3,30} )?(?:we|i) (?:always |usually |normally |only )?" + _HABIT +
              r" " + _NOT_A_HABIT + r"(?:my |our )?\S+ \S+", re.I)
ANSWERS_WORK = _lazy(r"\byou (?:used|put|wrote|made|added|did|have|forgot|keep|left|called|named|started|gave)\b|\bagain\b|^(?:no|not|too|way too|wrong)\b", re.I)
HOUSE = _lazy(
    r"^(?![^?]*\b" + _TROUBLED + r"\b)(?:"
    r"(?:we|i) (?:always |usually |normally )?(?:put|keep|name|call|start|end|write|format|leave|spell) (?:my|our|all|each|every|the|it) (?!up |off |down )[\w -]{2,30}? "
    r"(?:in|at|under|with|after|before|as|by|next to|on|without|out)\b"
    r"|i (?:don'?t|do not) (?:like|want|use|read) (?!(?:it|that|this|these|those|the|to|you|them|how|what|your|any\w*|help)\b)\w+"
    r"|(?:we|i) (?:don'?t|do not|never) " + _HABIT + r" " + _NOT_A_HABIT + r"\w+"
    r"|i like (?:my|our|all) [\w -]{2,30}? (?!(?:better|best|most)\b)\w+"
    r"|(?:all )?(?:my|our) (?:[\w-]+ ){0,2}[\w-]*[a-z]s (?:always |all )?" + _LAID_OUT +
    r"|(?:and |but )?" + _OURS + r",? (?!it |i |what |we )[\w -]{2,40}? " + _LAID_OUT +
    r"|(?:the |all |every )?[\w-]+(?: [\w-]+){0,2} (?:always |all )?" + _LAID_OUT +
    r"[^?]{0,80}\b(?:" + _OURS + r"|(?<!from )(?<!over )(?<!out )(?<!in )(?<!right )here)\W*$"
    r")", re.I)
COMPLAINT = _lazy(r"^(?:you (?:assumed|are|were|did|didn'?t|have|hallucinat|ignored|failed|drifted|need to do a "
                       r"better)|stop being|why)\b", re.I)
SCOPE = _lazy(r"\b(?:for (?:this|the) [\w -]{2,30}? only|for (?:this|the) (?:workshop|project|release|session|"
                   r"week|trip|event)|from now on|going forward|for now|this goes for any work i do|for any work i do|"
                   r"in this project|this time|today)\b", re.I)


def _values(sentence):
    found = []
    for pattern in (MONEY, DATE, CLOCK):
        found.extend(m.group(0) for m in pattern.finditer(sentence))
    return found[:4]


def classify_row(sentence, listed, ruled):
    """classify() for a sentence read from a list or a named setting. Under a heading such as "Rules:" every item
    is the user's rule, whatever its words, unless it asks something."""
    plain = EMPHASIS.sub("", sentence)
    found = classify(plain)
    label = LABEL.match(plain) if listed else None
    if found is None and label:
        found = classify(plain[label.end():])
    if ruled and not QUESTION.search(plain) and (found is None or found[0] == "try"):
        return "rule", "commitment"
    if ruled and found and found[0] == "reject":
        return "rule", "commitment"  # "Never commit keys" is a rule the user keeps, not an option they turned down
    return found


EMPHASIS = _lazy(r"\*\*|__|(?<!\w)[*_](?=\w)|(?<=\w)[*_](?!\w)")


def classify(sentence):
    """(kind, status) for one sentence of the user's own text, or None."""
    s = LEAD_IN.sub("", sentence.strip())
    if len(s) < 3 or QUESTION.search(s) or COMPLAINT.match(s):
        return None
    continuation = CONTINUE.match(s)
    if continuation:
        return ("constraint", "commitment") if continuation["resume"] and RESUME_LIMIT.search(s) else None
    mode = WORK_MODE.match(s)
    if mode:
        limit = s[mode.end():].strip().rstrip(".!")
        if not limit or all(_work_clause(part) for part in LIMIT_JOIN.split(limit)):
            return "constraint", "commitment"
        return None
    # Mentioning a mode in quoted or reported text does not convey permission.
    if WORK_MODE.search(s):
        for kind, status, pattern in CUES:
            if kind == "reject" and pattern.match(s):
                return kind, status
        return None
    if GOAL.search(s):
        return "goal", "commitment"
    leaving = SIGN_OFF.match(s)
    if leaving:
        # "Let's stop here for today, but don't merge it yet": what follows the goodbye can still decide.
        rest = re.sub(r"^[\s.!,;]*(?:(?:and|but|so)\b\s*)?", "", s[leaving.end():], flags=re.I)
        return classify(rest) if rest else None
    for kind, status, pattern in CUES:
        if pattern.search(s):
            # "No error this time." reports what happened; the rejection cue reads its shape as a refusal.
            if kind == "reject" and REPORT.match(s):
                return None
            return kind, status
    if len(s.split()) <= SHORT_WORDS:
        for kind, status, pattern in SHORT:
            if pattern.search(s):
                return kind, status
    if _values(s) and (CONSTRAINT.search(s) or DATED_ORDER.match(s)
                       or re.match(r"^(?:fine|ok(?:ay)?|right|yes|sure)\b", s, re.I)):
        return "constraint", "commitment"
    if len(s.split()) <= 4 and re.search(r"\bonly\b", s, re.I) and not REPORT.match(s):
        return "constraint", "commitment"
    if len(s) <= 240 and (HOUSE.search(s) or HABIT.search(s) and ANSWERS_WORK.search(s)):
        return "rule", "commitment"
    return None


def typed_sentences(prompt, R):
    """Sentences of the user's typed words in a prompt hook's text, in order."""
    return [sentence for sentence, _listed, _ruled in typed_rows(prompt, R)]


# "- x", "* x", "3. x", "2) x", "- [ ] x": the marker is no part of what the item says.
LIST_MARK = _lazy(r"^(?:[-*+\u2022\u2013]|\d{1,3}[.)])\s+(?:\[[ xX]\]\s+)?(?=\S)")
# "**Length:** at most 4 pages", "Metric: recall at 10": a named setting on a line of its own.
LABEL = _lazy(r"^[*_]{0,2}(?P<name>[A-Za-z][\w /'-]{1,30}?)[*_]{0,2}:[*_]{0,2}\s+(?=\S)")
# A line that says the list under it holds rules or decisions, and one that says it holds something else.
RULES_HEAD = _lazy(
    r"\b(?:rules?|constraints?|requirements?|decisions?|decided|agreed|guidelines?|limits?|restrictions?|standards?|"
    r"conventions?|preferences?|principles?|policy|policies|must(?: not)?|non[ -]?goals|out of scope|always|never|"
    r"acceptance criteria|criteria|what i want|i want|keep in mind|remember|settled|do not|don'?t|do'?s and don'?ts)\b", re.I)
OTHER_HEAD = _lazy(r"\b(?:questions?|open|undecided|issues?|problems?|bugs?|errors?|ideas?|options?|candidates?|examples?|"
                        r"background|context|notes?|logs?|findings?|results?|steps?|tasks?|to ?dos?|if you want|maybe|might)\b|\?", re.I)


def _heading(line):
    """Whether a line leads into a list, and whether the list holds the user's rules: True, False or None."""
    bare = line.strip(" #*_")
    marked = line.startswith("#") or (line.startswith("**") and line.endswith(("**", ":", "**:")))
    if not (bare.endswith(":") or marked) or len(bare.split()) > 16:
        return None
    last = re.split(r"(?<=[.!?])\s+", bare)[-1]
    return bool(RULES_HEAD.search(last)) and not OTHER_HEAD.search(last)


def _without_others(text):
    """The text without what it passes on from someone else. When it is unclear where their words end, they run
    to the end: a decision of the user's that is missed can be said again, one that is not theirs is worse."""
    if '"""' in text or "'''" in text:
        text = TRIPLE_QUOTED.sub("\n", text)
    if ":" in text or "---" in text:
        mail = MAIL.search(text)
        text = text[:mail.start()] if mail else text
    if ":\n" not in text:
        return text
    kept, theirs, spoken, fresh = [], False, False, False  # spoken: their words have begun
    for line in text.split("\n"):
        bare = line.strip(" \t*_#")
        if theirs and bare and fresh and OWN_AGAIN.match(bare):
            theirs = False
        if not theirs:
            kept.append(line)
            theirs, spoken = bool(bare.endswith(":") and HANDS_OVER.match(bare)), False
        elif bare:
            spoken = True
        fresh = theirs and spoken and not bare  # after a blank line, a new paragraph may be the user's
    return "\n".join(kept)


def typed_rows(prompt, R):
    """(sentence, whether it is a list item or a named setting, whether that list is headed as rules), in order."""
    if not isinstance(prompt, str) or prompt.lstrip().startswith(HOST_TEXT):
        return []
    text = R._typed_text(prompt[:READ_LIMIT * 2])[:READ_LIMIT]
    text = _without_others(ARGS_TAG.sub(" ", DROPPED_BLOCK.sub("\n", text)))
    out, fenced, ruled, in_list = [], False, False, False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced or REPLY_QUOTE.match(line) or not line.strip():
            continue
        line = line.strip()
        heading = _heading(line)
        listed = LIST_MARK.match(line)
        if listed:
            line = line[listed.end():]
        elif heading is not None:
            ruled, in_list = heading, False
        elif ruled and LABEL.match(line):
            listed = True
        elif in_list or ruled:
            ruled = False  # prose after the list, or where the list was expected
        in_list = bool(listed)
        first = len(out)
        start = 0
        for boundary in SENTENCE_BREAK.finditer(line):
            part = line[start:boundary.start()]
            # Keep a coordinated clause with the mode, including in examples.
            # Splitting off "and you may ..." could falsely propose permission.
            if part.endswith(";") and WORK_MODE.search(part) and (
                    LIMIT_PREFIX.match(line, boundary.start() - 1)
                    or re.match(r"(?:and|but)\b", line[boundary.end():], re.I)):
                continue
            out.append((part, in_list, ruled and in_list))
            start = boundary.end()
        out.append((line[start:], in_list, ruled and in_list))
        if ruled and in_list and len(out) > first + 1:
            # A rule told in two sentences is one rule: the words after the first explain it.
            out[first:] = [(line, True, True)] if len(line) <= 400 else out[first:]
    return out


def answer_fingerprint(quote, question, R):
    """An answer counts with its question: the same word to two questions is two decisions."""
    return fingerprint("%s\n%s" % (question[:160], quote), R) if question else fingerprint(quote, R)


def fingerprint(quote, R):
    return hashlib.sha256(R._fold(quote).casefold().encode("utf-8")).hexdigest()[:16]


def _in_force(record):
    items = record.get("items") or []
    replaced = {ref for item in items for ref in item.get("replaces") or []}
    return [item for item in items if item["id"] not in replaced and item.get("status") not in ("done", "rejected")]


def _reversal():
    """reversal.py beside this script, imported only for a decision made with items in the record."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import reversal
    finally:
        sys.path.pop(0)
    return reversal


def _changes(sentence, record, R):
    """Ids of in-force items this sentence may withdraw or correct, read the way `corrections` reads a turn."""
    items = _in_force(record)
    hits = []
    for tokens, _actor, _fragment in R._withdrawals(sentence):
        for item in items:
            if R._advisory_match(tokens, R._subject(R._advisory_words(item["text"]))):
                hits.append(item["id"])
    if not hits:
        for _index, target, _restores, _excerpt in R._named_corrections([sentence], tokenize=R._advisory_names):
            for item in items:
                words = (R._advisory_names(item["text"]) | R._advisory_names(item["quote"])
                         | R._advisory_names(item.get("scope") or ""))
                if target and target <= words:
                    hits.append(item["id"])
    if not hits:
        ranked, _origins = R._lookup_rank(items, {}, sentence)
        terms = R._lookup_terms(sentence)
        for item in ranked[:1]:
            # "Let's" and "always" in both say nothing about what either decides.
            shared = (terms & R._lookup_terms(item["text"] + " " + item["quote"])) - _reversal().EMPTY - {"let", "s", "t"}
            if len(shared) >= 2:
                hits.append(item["id"])
    return list(dict.fromkeys(hits))[:3]


def _lifted(sentence, record):
    """The kind and status of a sentence that decides only because of what the record holds: "Emojis are fine in the
    README" after "No emojis in the README"."""
    if not record.get("items") or len(sentence.split()) > SHORT_WORDS or QUESTION.search(sentence) or \
            COMPLAINT.match(sentence) or WORK_MODE.search(sentence) or not _turned_around(sentence, "correct", record, lifts=True):
        return None
    return "correct", "commitment"


def _turned_around(sentence, kind, record, lifts=False):
    """Ids of the items, ruled out and put off ones too, that this sentence reverses or answers anew."""
    items = record.get("items") or []
    replaced = {ref for item in items for ref in item.get("replaces") or []}
    items = [item for item in items if item["id"] not in replaced and item.get("status") not in ("done", "exploring", "draft")]
    # A limit on how to work ("keep this task in the background") is narrowed by the next one, not turned around.
    if not items or kind in ("goal", "answer") or WORK_MODE.search(sentence) or CONTINUE.match(sentence):
        return []
    reversal = _reversal()
    sentence = EMPHASIS.sub("", sentence)
    return reversal.lifts(sentence, items) if lifts else reversal.about(sentence, items)


def _new_facts(sentence, record):
    """Ids of the decisions of which this statement gives a value or a place anew."""
    if QUESTION.search(sentence) or COMPLAINT.match(sentence) or len(sentence.split()) > 40:
        return []
    items = [item for item in _in_force(record) if item.get("status") not in ("deferred", "rejected")]
    return _reversal().new_values(EMPHASIS.sub("", sentence), items)[:3] if items else []


def _work_scope(quote):
    # Identify the family even on old "adopt" rows with unrecognized wording.
    # Losing recognition of a suffix must never enable substring settlement.
    continuation = CONTINUE.match(quote)
    return bool(WORK_MODE.match(quote) or
                (continuation and continuation["resume"] and RESUME_LIMIT.search(quote)))


def _work_commitments(record, R):
    """Index current items by ID. The same words can govern different scopes."""
    items = record.get("items") or []
    replaced = {ref for item in items for ref in item.get("replaces") or []}
    return {item["id"]: (R._fold(item.get("quote") or ""), R._fold(item.get("scope") or ""))
            for item in items if item.get("id") and item["id"] not in replaced
            and item.get("status", "commitment") == "commitment"}


def _work_match(commitments, quote, scope, R):
    # Use a stable ID only among equivalent current commitments.
    target = (quote, R._fold(scope or ""))
    return min((key for key, value in commitments.items() if value == target), default=None)


ANSWER_WORDS = 12
ASSENT = _lazy(r"^(?:yes|yep|yeah|ok(?:ay)?|sure|agreed|approved|confirmed)\b", re.I)


# What the user reports as done in the world: nothing in the files shows it, so a later session cannot know it.
_DONE_ACT = (r"(?:bought|booked|ordered|paid(?! attention)|registered(?! that\b)|signed(?! (?:in|out|up)\b)|submitted|cancell?ed|reserved|"
             r"hired|mailed|emailed|called(?! (?:it|this|that|them)\b)|sent(?! (?:you|me|it back|from)\b)|told(?! (?:you|users)\b)|filed|"
             r"published|deployed|merged|released|shipped|launched(?! into\b)|delivered|uploaded|transferred|handed in|created|"
             r"finished(?! \w+ing\b)|closed|renewed|moved(?= .* to\b)|picked up|applied for|agreed (?:with|on)|met with|spoke (?:to|with)|"
             r"talked to|got(?= the\b| (?:a|an|our|my) (?:permit|grant|loan|licen[sc]e|visa|quote|refund|answer|reply|offer)\b))")
_DONE_STATE = (r"(?:done|finished|complete[d]?|approved|signed|paid|settled|booked|live|online|merged|shipped|sent|ordered|bought|written|"
               r"printed|uploaded|published|deployed|submitted|registered|renewed|delivered|arrived|confirmed|in place|closed)")
# After the act stands what it was done to ("Booked the hut"); "Booked seats are grey" describes a kind of thing.
_ITS_OBJECT = r"(?=\s+(?:the|a|an|my|our|his|her|their|it|them|him|for|to|with|on|\d|(?-i:[A-Z])[\w.-]*)\b|\s*[,.!;]|\s*$)"
_ENDS = (r"(?=\s*[,.;!]|\s*$| (?:since|now|yesterday|today|last|and)\b| this (?:morning|week)\b| on \w+day\b)")
_NAMED = r"(?!(?:it|that|this|these|those|what|which|when|once|if|until|after|before|nothing|everything|i|we|you|there|here)\b)(?:the |my |our )?"
PROGRESS = _lazy(r"^(?:(?:ok(?:ay)?|good(?: news)?|great|fine|yes|so|and|also|update|news|by the way|btw)\s*[,.:!]?\s+){0,2}(?:"
                 r"(?:i|we)(?:'ve| have)?\s+(?:just |already |now |finally )*(?:set up|" + _DONE_ACT + r")\b"
                 r"|(?:just |already |now |finally )*" + _DONE_ACT + _ITS_OBJECT +
                 r"|" + _NAMED + r"(?!test\b|build\b)[\w.'-]+(?: [\w.'-]+){0,4}? (?:(?:is|are|has|have|was|were)(?: been)? (?:now |all |already |finally )?)?"
                 + _DONE_STATE + _ENDS +
                 r"|" + _NAMED + r"[\w.'-]+(?: [\w.'-]+){0,2}? (?:has |have |just |already ){0,2}(?:came (?:through|back)|signed off|said yes|agreed|"
                 r"accepted|(?:approved|confirmed|sent|delivered|signed|fixed|finished|paid|booked|ordered)(?= (?:the|a|an|our|my|for)\b)))", re.I)
# "Once it is done", "not yet", "tell me when": no report. Nor is what the user wants, or how the program behaves.
NO_REPORT = _lazy(r"\?|\b(?:not|never|until|unless|if|when|once|almost|should|will|would|must|can|cannot|could|twice|empty|blank|wrong|broken|"
                  r"but|fails?|error|crash\w*|nothing|mess|same|impression|hint|feeling|idea|like you said|as you|says?|shows?|want|add|write|make|mark|"
                  r"only after|as soon as|by (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b|n't\b", re.I)


def _progress(sentence):
    """A step of the work that the user reports as done, or None."""
    words = EMPHASIS.sub("", sentence).strip()
    if 2 <= len(words.split()) <= 30 and PROGRESS.match(words) and not NO_REPORT.search(words):
        return "progress", "done"
    return None


def _is_a_decision(quote):
    """Whether the quote of an objective is one sentence that sets a limit and names no goal: an agent may take
    "We never write to the CSV" as the words for its goal, and that still has to reach the items. "Let's book the
    hall" can be both and stays the goal."""
    kind_status = classify(quote) if len(SENTENCE_BREAK.split(quote.strip())) == 1 else None
    return bool(kind_status) and kind_status[0] in ("reject", "constraint", "rule", "defer")


def _steps(rows, prompt, held, dismissed, R):
    """A proposal for the plan this message lays out in steps, unless the record holds it or it was dismissed."""
    if len(rows) < 1 or len(prompt) < 30:
        return None
    try:
        import steps
    except ImportError:
        return None
    text = R._typed_text(prompt[:READ_LIMIT * 2])[:READ_LIMIT]
    found = steps.plan(rows, text)
    if not found:
        return None
    quote = R._fold(found[0])
    if not R._quote_in(quote, R._fold(R._message_text(prompt))) or any(R._quote_in(quote, old) for old in held) \
            or fingerprint(found[0], R) in dismissed:
        return None
    return dict(quote=found[0], kind="steps", status="commitment", steps=found[1])


def candidates(prompt, record, R, dismissed=(), asked=None):
    """Proposal dicts (without id, session, at, state) for one prompt, at most MAX_FROM_PROSE from its prose
    and MAX_FROM_LIST from its lists.

    asked: the question the agent's last message ended on, if any; a short reply that is not
    itself a question then answers it, and an answer to the agent's question is the user's choice.
    """
    message = R._fold(R._message_text(prompt))
    held = [R._fold(item.get("quote") or "") for item in record.get("items") or []]
    objective = (record.get("objective") or {}).get("quote") or ""
    if not _is_a_decision(objective):
        held.append(R._fold(objective))
    held = [quote for quote in held if quote]
    commitments = _work_commitments(record, R)
    rank = {kind: n for n, (kind, _status, _pattern) in enumerate(CUES)}
    rank["goal"] = -1
    found = []
    rows = typed_rows(prompt, R)
    sentences = [sentence for sentence, _listed, _ruled in rows]
    reply = " ".join(sentences)
    if asked and CHOICE_QUESTION.search(asked) and not ACTION_REQUEST.search(asked) \
            and sentences and len(reply.split()) <= ANSWER_WORDS and not any(
            QUESTION.search(x) or CONTINUE.match(x) or COMPLAINT.match(x) or WORK_MODE.search(x) for x in sentences) \
            and not any(classify(x) for x in sentences):
        quote = R._fold(reply) if len(sentences) > 1 else R._fold(sentences[0])
        if R._quote_in(quote, message) and answer_fingerprint(quote, asked, R) not in dismissed and not any(
                R._quote_in(old, quote, ignore_negation=True) for old in held):
            return [dict(quote=reply if len(sentences) > 1 else sentences[0], kind="answer", status="commitment",
                         answers=asked[:160])]
    for sentence, listed, ruled in rows:
        if len(sentence) > 400:
            continue
        kind_status = classify_row(sentence, listed, ruled) or _lifted(sentence, record)
        anew = _new_facts(sentence, record) if not kind_status or kind_status[0] in ("correct", "constraint", "adopt") else []
        kind_status = kind_status or (("correct", "commitment") if anew else _progress(sentence))
        if not kind_status:
            continue
        quote = R._fold(sentence)
        # The quote must be found exactly as the Stop gate will look for it.
        if not R._quote_in(quote, message):
            continue
        # A sentence the record already quotes is held, unless one negates the other: that reverses
        # the decision. A short quote ("Yes") inside a longer sentence says too little to hold it.
        scope = SCOPE.search(sentence)
        # "Yes" says too little without the question it answers, and a second "Yes" is another decision.
        answered = (asked and sentence is sentences[0] and not listed and kind_status[0] == "adopt"
                    and len(quote.split()) <= 4 and ASSENT.match(quote) and not ACTION_REQUEST.search(asked))
        if _work_scope(quote):
            if _work_match(commitments, quote, scope.group(0) if scope else None, R):
                continue
        elif not answered and any(R._quote_in(quote, old) or (kind_status[0] != "constraint" and len(old.split()) >= 3
                                            and R._quote_in(old, quote)) for old in held):
            continue
        if (answer_fingerprint(sentence, asked, R) if answered else fingerprint(sentence, R)) in dismissed:
            continue
        kind, status = kind_status
        row = dict(quote=sentence, kind=kind, status=status)
        if answered:
            row["answers"] = asked[:160]
        if scope:
            row["scope"] = scope.group(0)
        changes = _changes(sentence, record, R) if kind in ("reject", "correct", "defer", "rule") else []
        changes = list(dict.fromkeys(changes + anew + _turned_around(sentence, kind, record)))[:3]
        if changes:
            row["changes"] = changes
        values = _values(sentence)
        if values:
            row["values"] = values
        found.append((row, listed))
    steps = _steps(rows, prompt, held, dismissed, R)
    if steps:
        # The plan holds its own list items; a "no" or a limit among them still counts for itself.
        whole = R._fold(steps["quote"])
        found = [(row, listed) for row, listed in found
                 if row["kind"] in ("reject", "constraint") or R._fold(row["quote"]) not in whole]
    # Prose holds a decision or two among other sentences; a list is mostly what the user wants kept, item by item.
    prose = [row for row, listed in found if not listed]
    words = sum(len(sentence.split()) for sentence, listed, _ruled in rows if not listed)
    limit = min(MAX_FROM_PROSE, max(MAX_PER_PROMPT, 1 + words // 60))
    best = sorted(prose, key=lambda row: rank.get(row["kind"], len(rank)))[:limit]
    kept = [row for row, listed in found if listed or any(row is one for one in best)]
    lead = [steps] if steps else []
    if len(kept) == len(best):
        return lead + best
    return lead + kept[:MAX_FROM_LIST + len(best)]


# A numbered or lettered entry of the agent's message: "1. ...", "**2. Appendix:** ...", "a) ...", "Option B: ...".
ENTRY = _lazy(r"^(?P<indent>[^\S\n]*)(?:[-*\u2022][^\S\n]+)?(?:\*\*|__)?(?:(?:option|question|q)[^\S\n]*)?\(?"
              r"(?P<key>\d{1,2}|[A-Ha-h])[.):](?:\*\*|__)?[^\S\n]+(?P<text>\S.*)$", re.I | re.M)
ASKS_TO_PICK = _lazy(r"\b(?:which|pick|choose|prefer|let me know|your call|go with|option)\b", re.I)
# "1b 2a": a question's number with the letter of an option it lists.
COMPACT = _lazy(r"^\W*(?:\d{1,2}[a-h]\b[\s,;.]*(?:and\s+)?)+(?:please|thanks?)?\W*$", re.I)
NUMBERED = _lazy(r"(?:^|(?<=[\n,;.)\s]))(?:#|q|\()?(?P<key>\d{1,2})(?P<mark>[^\S\n]*[.):](?=\s|[A-Za-z])|[^\S\n]+[-\u2013\u2014=](?=\s))?"
                 r"[^\S\n]*(?=\S)", re.I)
PICK = _lazy(r"^(?:(?:ok(?:ay)?|yes|yeah|yep|sure)[,.!]*\s+)?(?:(?:please|just|i'?d|i'?ll|we'?ll|let'?s|i|we)\s+)*"
             r"(?:(?:go with|go|do|use|pick|choose|take|prefer|like|say|want)\s+)?(?:for\s+)?(?:the\s+)?(?:#|no\.?\s*|option\s+|number\s+|choice\s+)?"
             r"(?P<key>\d{1,2}|[a-h]|first|second|third|fourth|last)\b(?:\s+(?:one|option))?"
             r"(?=\s*(?:$|[.,;!]|please\b|but\b|and\b|with\b|since\b|because\b|for now\b|thanks?\b))", re.I)
ORDINALS = {"first": 0, "second": 1, "third": 2, "fourth": 3, "last": -1}
LEFT_TO_AGENT = _lazy(r"^(?:it'?s |that'?s )?(?:your (?:call|choice|pick)|up to you|you (?:decide|choose|pick)|whatever|"
                      r"either|any|don'?t care|no preference|dunno|idk|i don'?t know|skip(?: (?:it|this|that))?|n/?a|see above)\b", re.I)


def _plain(text):
    return " ".join(EMPHASIS.sub("", text).split())


def asked_list(text):
    """(questions, options) of the agent's last message: {number: question} for a numbered list with a question in
    it, and {key: option} for a list to pick from; a question's own options have the key (number, letter)."""
    entries, questions, options = list(ENTRY.finditer(text or "")), {}, {}
    if not entries:
        return questions, options
    outer = min(len(match.group("indent").expandtabs()) for match in entries)
    top, bodies = None, []
    for index, match in enumerate(entries):
        end = entries[index + 1].start() if index + 1 < len(entries) else len(text)
        body = text[match.start("text"):end].split("\n\n", 1)[0]
        key = match.group("key").lower()
        nested = len(match.group("indent").expandtabs()) > outer or (key.isalpha() and top is not None and top.isdigit())
        if nested:
            if top is not None:
                options[top, key] = _plain(match.group("text"))
            continue
        top = key
        bodies.append((key, body))
    closing = asked_from(text)
    # The list asks when an entry has a question; a list to pick from is followed by one.
    if any("?" in body for _key, body in bodies):
        for key, body in bodies:
            if key.isdigit():
                line = _plain(body)
                questions[key] = line[:line.index("?") + 1] if "?" in line else line
    elif len(bodies) > 1 and (closing or ASKS_TO_PICK.search(text[entries[-1].start("text"):])):
        options.update((key, _plain(body)) for key, body in bodies)
    return questions, options


def _numbered_pieces(line, questions):
    """[(number, start, end)] of the answers in one line of a reply, their numbers rising, the first at its start."""
    found, last = [], 0
    for match in NUMBERED.finditer(line):
        number = int(match.group("key"))
        if match.group("key") not in questions or number <= last or (not found and line[:match.start()].strip(" \t*->(")):
            continue
        # A bare number in the middle counts after a comma, or as the next question: "1 yes 2 no", not "1 at 2 pm".
        if found and not match.group("mark") and not re.search(r"[,;.]\s*(?:and\s+)?$", line[:match.start()]) and not (
                number == last + 1 and not found[0][0].group("mark") and len(line.split()) <= 3 * len(questions)):
            continue
        found.append((match, number))
        last = number
    return [(match, found[n + 1][0].start() if n + 1 < len(found) else len(line)) for n, (match, _number) in enumerate(found)]


def numbered_answers(prompt, text, record, R, known=()):
    """(proposals, the rest of the reply, questions it left open) for a reply that answers the agent's numbered
    questions by number or picks from its list, or None when it does neither."""
    questions, options = asked_list(text)
    typed = R._message_text(prompt)
    if not (questions or options) or not typed.strip():
        return None
    pairs, rest = [], []
    if questions and COMPACT.match(typed.strip()) and all((key, letter.lower()) in options for key, letter in
                                                         re.findall(r"(\d{1,2})([a-h])\b", typed, re.I)):
        pairs = [(key, key + letter, options[key, letter.lower()]) for key, letter in
                 re.findall(r"(\d{1,2})([a-h])\b", typed, re.I)]
    elif questions:
        lines, marked = typed.split("\n"), False
        for line in lines:
            pieces = _numbered_pieces(line, questions)
            if not pieces:
                rest.append(line)
                continue
            marked = marked or len(pieces) > 1 or bool(pieces[0][0].group("mark"))
            for match, end in pieces:
                key, words = match.group("key"), line[match.end():end].strip().rstrip(",;").rstrip()
                if words.endswith(".") and not words.endswith(".."):
                    words = words[:-1]
                pairs.append((key, words, options.get((key, words.lower().strip("(). ")))))
        if not marked:
            return None  # "3 hours is too long" starts with a number and answers nothing
    if pairs:
        rows = []
        for key, words, picked in pairs:
            if not words or QUESTION.search(words) or LEFT_TO_AGENT.match(words):
                continue
            kind, status = classify(words) or ("answer", "commitment")
            rows.append(_answer_row(words, questions[key], picked, "deferred" if kind == "defer" or words.lower() in (
                "later", "not now") else "uncertain" if kind == "uncertain" else "commitment"))
        given = {key for key, words, _picked in pairs if words}
        left = [question for key, question in questions.items() if key not in given and "?" in question]
        return _unheld(rows, record, R, known), "\n".join(rest), left
    if questions or QUESTION.search(typed.strip()):
        return None
    reply = " ".join(typed.split())
    pick = PICK.match(reply)
    if not pick or len(reply.split()) > 2 * ANSWER_WORDS:
        return None
    key = pick.group("key").lower()
    names = [name for name in options if isinstance(name, str)]
    if key in ORDINALS:
        key = names[ORDINALS[key]] if ORDINALS[key] < len(names) else None
    if key not in names:
        return None
    return _unheld([_answer_row(typed.strip(), asked_from(text), options[key], "commitment")], record, R, known), "", []


def _answer_row(words, question, picked, status):
    row = dict(quote=words, kind="answer", status=status)
    if question:
        row["answers"] = question[:160]
    if picked:
        row["picked"] = picked[:160]
    return row


def _unheld(rows, record, R, known):
    """The answers not proposed before; one of three words or more that an item quotes is recorded already."""
    held = [R._fold(item.get("quote") or "") for item in record.get("items") or []]
    return [row for row in rows if answer_fingerprint(row["quote"], row.get("answers"), R) not in known
            and not (len(row["quote"].split()) >= 3 and R._fold(row["quote"]) in held)]


TAIL_BYTES = 256 * 1024


def asked_from(text):
    """The last question line of an assistant message, or None."""
    if not isinstance(text, str):
        return None
    for line in reversed(text.strip().splitlines()):
        line = line.strip().strip("*_ ")
        if line.endswith("?") and len(line.split()) >= 3:
            return line[-200:]
    return None


def tail_entries(transcript_path):
    """Parsed transcript entries from the last TAIL_BYTES (the first, possibly cut, line is skipped)."""
    try:
        if not stat.S_ISREG(os.stat(transcript_path).st_mode):
            return []
        with open(transcript_path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - TAIL_BYTES))
            tail = handle.read().decode("utf-8", "replace")
    except (OSError, TypeError, ValueError):
        return []
    lines = tail.splitlines()[1 if size > TAIL_BYTES else 0:]
    entries = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def _texts(entry):
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text"
            and isinstance(b.get("text"), str)] if isinstance(content, list) else []


def last_assistant_text(entries):
    for entry in reversed(entries):
        if entry.get("type") == "assistant":
            texts = _texts(entry)
            if texts:
                return texts[-1]
    return None


def dialog_answers(entries, R, prompt=None):
    """(question, answer) for each question-dialog answer since the user's last typed prompt.

    The prompt being submitted may already be the transcript's last typed entry; answers before it count."""
    asked, questions, found, before, last_typed = set(), {}, [], [], None
    for entry in entries:
        message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
        content = message.get("content")
        if entry.get("type") == "assistant" and isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "AskUserQuestion":
                    asked.add(block.get("id"))
                    items = (block.get("input") or {}).get("questions") or []
                    questions[block.get("id")] = [q.get("question") for q in items if isinstance(q, dict)]
            continue
        if entry.get("type") != "user" or R._not_the_users(entry):
            continue
        if "toolUseResult" not in entry:
            text = R._message_text(content)
            if text:
                before, found, last_typed = found, [], text
            continue
        words = R._dialog_words(entry, content, asked)
        result = entry.get("toolUseResult")
        mapping = result.get("answers") if isinstance(result, dict) and isinstance(result.get("answers"), dict) else {}
        ids = [b.get("tool_use_id") for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] \
            if isinstance(content, list) else []
        default = next((q for i in ids for q in questions.get(i, []) if q), None)
        for word in words:
            question = next((q for q, a in mapping.items() if a == word or (isinstance(a, list) and word in a)), default)
            found.append((question, word))
    if not found and isinstance(prompt, str) and last_typed is not None and R._fold(last_typed) == R._fold(R._message_text(prompt)):
        return before
    return found


def dialog_candidates(answers, record, R, known=()):
    """Proposals for question-dialog answers: an option the user picked is their choice, quoted exactly."""
    held = [R._fold(item.get("quote") or "") for item in record.get("items") or []]
    out = []
    for question, word in answers:
        word = word.strip()
        if not word or QUESTION.search(word) or CONTINUE.match(word) or answer_fingerprint(word, question, R) in known:
            continue
        if len(word.split()) > ANSWER_WORDS and not classify(word):
            continue
        # A short pick ("Yes") says too little to match a recorded item; its question tells them apart.
        if len(word.split()) >= 3 and any(R._fold(word) == old for old in held):
            continue
        row = dict(quote=word, kind="dialog", status="commitment")
        if question:
            row["answers"] = question[:160]
        out.append(row)
    return out[:MAX_DIALOG]


# ---------------------------------------------------------------- store


def pending_path(record_path):
    return os.path.join(os.path.dirname(os.path.abspath(record_path)), PENDING_NAME)


def load_store(record_path, R):
    path = pending_path(record_path)
    if not os.path.lexists(path):
        return {"version": 1, "next": 1, "proposals": [], "dismissed": []}
    with open(path, encoding="utf-8") as handle:
        store = R._loads(handle.read())
    if not isinstance(store, dict) or not isinstance(store.get("proposals"), list):
        raise ValueError("PENDING_UNREADABLE")
    store.setdefault("dismissed", [])
    store.setdefault("next", 1 + len(store["proposals"]))
    return store


def save_store(record_path, store):
    import tempfile
    path = pending_path(record_path)
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".pending-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(store, handle, indent=1, ensure_ascii=False)
        os.replace(temp, path)
    except OSError:
        os.unlink(temp)
        raise


def _now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)


def forget(row, state):
    """A proposal settled without being recorded keeps no words, the user's or the agent's question."""
    row.update(state=state, quote=None)
    for field in ("scope", "values", "answers", "picked", "due"):
        row.pop(field, None)


def lapse(store, R, now=None):
    """Pending proposals older than LAPSE_DAYS lapse and lose their words; the store stays bounded.

    Returns True when the store changed and needs saving."""
    now = now or _now()
    changed = False
    for row in store["proposals"]:
        if row.get("state") != "pending":
            continue
        try:
            at = datetime.datetime.fromisoformat(row["at"].replace("Z", "+00:00"))
        except (KeyError, ValueError, AttributeError):
            continue
        if (now - at).days >= LAPSE_DAYS:
            forget(row, "lapsed")
            changed = True
    extra = len(store["proposals"]) - MAX_STORE
    if extra > 0:
        # Settled rows go first, oldest first; pending ones only when nothing settled is left.
        settled = [r for r in store["proposals"] if r.get("state") != "pending"]
        drop = {id(r) for r in settled[:extra]}
        kept = [r for r in store["proposals"] if id(r) not in drop]
        store["proposals"] = kept[-MAX_STORE:]
        changed = True
    if len(store["dismissed"]) > MAX_DISMISSED:
        store["dismissed"] = store["dismissed"][-MAX_DISMISSED:]
        changed = True
    return changed


def session_digest(session_id):
    if not (isinstance(session_id, str) and session_id):
        return ""
    return hashlib.sha256(session_id.encode("utf-8", "replace")).hexdigest()[:12]


# ---------------------------------------------------------------- show


ADD_HINT = ('Record the ones that affect later work: python3 "%s" add --record "%s" --from P<n> --text "<what it decides, '
            'in your words>" (--status, --scope or --replaces ID change the suggestion). %sSkip the rest; they lapse.')
SEVERAL_HINT = "Several at once, each in the user's own words: --from %s-%s, or a list such as P1,P4. "


def _restore_partial_bindings(store, record, R):
    """Recover old adoptions bound to a still-current prefix, before applying normal expiry."""
    by_id = _work_commitments(record, R)
    changed = False
    for row in store["proposals"]:
        if row.get("kind") != "adopt" or not row.get("state", "").startswith("recorded:"):
            continue
        old, _ = by_id.get(row["state"].split(":", 1)[1], ("", ""))
        quote = R._fold(row.get("quote") or "")
        if (old and WORK_MODE.match(old) and quote != old and quote.startswith(old)
                and R._quote_in(old, quote) and classify(quote) == ("constraint", "commitment")):
            row["state"] = "pending"
            changed = True
    return changed


def settle(store, record, R):
    """Settle hand-recorded proposals. Work limits require the full directive in both directions."""
    commitments = _work_commitments(record, R)
    held = [(item["id"], R._fold(item.get("quote") or "")) for item in record.get("items") or []
            if isinstance(item, dict)]
    changed = False
    for row in store["proposals"]:
        if row.get("state") != "pending" or not row.get("quote"):
            continue
        quote = R._fold(row["quote"])
        if _work_scope(quote):
            matched = _work_match(commitments, quote, row.get("scope"), R)
            if matched:
                row["state"] = "recorded:%s" % matched
                changed = True
            continue
        constraint = row.get("kind") == "constraint"
        for item_id, old in held:
            if old and (R._quote_in(quote, old, ignore_negation=not constraint) or (
                    not constraint and row.get("kind") != "steps" and len(old.split()) >= 3 and R._quote_in(old, quote, ignore_negation=True))):
                row["state"] = "recorded:%s" % item_id
                changed = True
                break
    return changed


def _line(row, R, state=False):
    extra = (" (scope: %s)" % row["scope"]) if row.get("scope") else ""
    if row.get("due"):
        extra += " (%s %s)" % ("until" if row.get("status") == "deferred" else "due",
                               R._due().day_text(datetime.date.fromisoformat(row["due"])))
    extra += (" (may change %s)" % ", ".join(row["changes"])) if row.get("changes") else ""
    if row.get("steps"):
        extra += " (the plan, %d steps: one item, so a later session can pick up the ones left)" % row["steps"]
    if row.get("answers"):
        question = row["answers"] if len(row["answers"]) <= 80 else row["answers"][:79] + "\u2026"
        extra += " (answers: %s)" % R._display_json(question)
    if row.get("picked"):
        extra += " (that is: %s)" % R._display_json(row["picked"] if len(row["picked"]) <= 80 else row["picked"][:79] + "\u2026")
    head = "%s %s" % (row["id"], row.get("state")) if state else row["id"]
    return "%s [%s] %s%s" % (head, row.get("status"), R._display_json(row.get("quote")), extra)


def show_lines(args, payload, record, R, script):
    """Lines for the prompt hook: this prompt's new proposals, shown once. After a compaction
    (no prompt), this session's still-pending proposals, since the context that showed them is gone."""
    if not isinstance(payload, dict):
        return []
    prompt = payload.get("prompt")
    compact = payload.get("source") == "compact"
    if not isinstance(prompt, str) and not compact:
        return []
    store = load_store(args.record, R)
    dirty = _restore_partial_bindings(store, record, R)
    dirty = lapse(store, R) or dirty
    dirty = settle(store, record, R) or dirty
    digest = session_digest(payload.get("session_id"))
    rows, left_open, shown = [], [], SHOWN
    carried = _carry_over(store, record, R, payload.get("session_id")) if isinstance(prompt, str) else []
    known = _known(store, digest, R)
    texts, mark = R.midturn_messages(payload)
    # A compaction in the middle of a turn: what the user typed in it goes with the context unless it is shown now.
    earlier = _store_rows(store, _from_messages(texts, record, R, known), digest, R)
    if isinstance(prompt, str):
        transcript = payload.get("transcript_path")
        entries = tail_entries(transcript) if isinstance(transcript, str) else []
        last = last_assistant_text(entries)
        asked = asked_from(last)
        numbered = numbered_answers(prompt, last, record, R, known)
        if numbered:
            said, rest, left_open = numbered
            said = said + candidates(rest, record, R, known)
            shown = max(shown, len(said))
        else:
            # A reply without numbers to several questions answers them together, not the last one alone.
            questions = asked_list(last)[0]
            asked = " / ".join(questions.values()) if asked and len(questions) > 1 else asked
            said = candidates(prompt, record, R, known, asked)
        new = dialog_candidates(dialog_answers(entries, R, prompt), record, R, known) + said
        if len(said) > SHOWN:
            shown = MAX_FROM_LIST + MAX_FROM_PROSE  # a brief's rules: each is shown, this once
        rows = _store_rows(store, new, digest, R)
        head = "rumbo: this message may hold decisions the record does not have yet (the user's exact words):"
    else:
        rows = [r for r in store["proposals"] if r.get("state") == "pending" and digest and r.get("session") == digest
                and r not in earlier]
        shown = MAX_FROM_LIST
        head = "rumbo: shown before the compaction and not yet recorded (the user's exact words):"
    if dirty or earlier or carried or (rows and isinstance(prompt, str)):
        save_store(args.record, store)
    R.mark_midturn(payload.get("session_id"), mark)
    lines = [CARRIED_HEAD] + ["%s (said %s)" % (_line(row, R), _said_on(row)) for row in carried] if carried else []
    lines += [MIDTURN_HEAD] + [_line(row, R) for row in earlier] if earlier else []
    if rows:
        lines += [head] + [_line(row, R) for row in rows[:shown]]
    if len(rows) > shown:
        lines.append("... and %d more: %s (record.py pending shows them)" % (
            len(rows) - shown, ", ".join(r["id"] for r in rows[shown:])))
    if lines:
        lines.append(_hint(carried + earlier + rows, args, script))
    unsure = _unsure(prompt, record, R, rows) if isinstance(prompt, str) and not numbered else []
    if unsure:
        lines.append(UNSURE % ("; ".join(R._display_json(sentence) for sentence in unsure), script, args.record))
    if left_open:
        lines.append(LEFT_OPEN % "; ".join(R._display_json(question[:160]) for question in left_open[:MAX_DIALOG]))
    return lines


UNSURE = ('rumbo: the user also wrote: %s. Only if that holds for later work too (a rule, a limit), record it: python3 "%s" add '
          '--record "%s" --quote "<that sentence>" --text "<what it decides>"')


def _unsure(prompt, record, R, rows):
    """Up to two sentences that have a word rules often have and are neither proposed nor in the record. The patterns
    cannot tell whether they settle anything; the agent can."""
    held = [R._fold(row["quote"]) for row in rows] + [R._fold(item["quote"]) for item in record.get("items") or []]
    out = []
    for sentence, _listed, _ruled in typed_rows(prompt, R):
        words = R._fold(sentence)
        if "?" not in sentence and len(sentence) <= 300 and (R.MAYBE_SETTLED.search(sentence) or HABIT.search(sentence)) and not classify(sentence) \
                and not COMPLAINT.match(sentence) and not any(words in quote or quote in words for quote in held):
            out.append(sentence)
    return out[:2]


CARRIED_HEAD = ("rumbo: proposed in an earlier session and never recorded (the user's exact words). Shown this once. If one "
                "bears on this work and still holds, record it; if you cannot tell, ask the user in one line:")


THIS_SESSION = _lazy(r"\b(?:this|the current) (?:session|chat|conversation|turn|run|time)\b|\b(?:for|right) now\b"
                     r"|\btoday\b|\btonight\b", re.I)


def _said_on(row):
    return datetime.datetime.fromisoformat(row["at"].replace("Z", "+00:00")).astimezone().date().isoformat()


def _carry_over(store, record, R, session_id):
    """At a session's first prompt, the latest proposals that earlier sessions left pending; they become this
    session's, so a compaction shows them again and no later session does. A permission to act and a limit on how
    to work ("keep this task in the background") are not carried: they were for the work of that session."""
    marker = R._marker_path(session_id, ".carried")
    if marker is None or R._background_rows(record):
        return []
    try:
        with R._open_marker(marker):
            return []
    except FileNotFoundError:
        pass
    except OSError:
        return []
    try:
        with R._open_marker(marker, "w") as handle:
            handle.write("1")
    except OSError:
        return []  # without the marker, every prompt would look like the first
    digest = session_digest(session_id)
    rows = [row for row in store["proposals"] if row.get("state") == "pending" and row.get("quote")
            and row.get("session") != digest and not row.get("carried")
            and row.get("status") != "authorized" and row.get("kind") != "goal" and not ORDER_NOW.match(row["quote"])
            and not _work_scope(row["quote"]) and not THIS_SESSION.search(row["quote"])]
    # Said in two sessions: the later one.
    rows = list({answer_fingerprint(row["quote"], row.get("answers"), R): row for row in rows}.values())
    rows = sorted(rows, key=lambda row: row["at"])[-MAX_CARRIED:]
    for row in rows:
        row.update(said_in=row.get("session"), session=digest, carried=True)
    return rows


# "Start with the domain: suggest three names.", "Go ahead": an order for the session it was said in.
ORDER_NOW = _lazy(r"^(?:(?:ok(?:ay)?|yes|great|fine|good|please|now|then|just|let'?s)[,.]?\s+)*(?:start (?:with|by|on)|begin (?:with|by)|go ahead|"
                  r"go on|do (?:it|that|this|the)|carry on|continue|proceed|next)\b(?!.*\b(?:always|every|from now on|each)\b)", re.I)


LEFT_OPEN = "rumbo: this message leaves open what you asked: %s. Go on with your suggested answer as a stated assumption."


def _known(store, digest, R):
    """Fingerprints of what is not proposed again. A different session cannot see this session's pending work
    after compaction. Current commitments are checked against the record itself, not an old proposal."""
    known = set(store["dismissed"])
    for row in store["proposals"]:
        quote = row.get("quote")
        if quote and (not _work_scope(quote) or (row.get("state") == "pending" and row.get("session") == digest)):
            known.add(answer_fingerprint(quote, row.get("answers"), R))
    return known


HAS_DAY = _lazy(r"\b(?:\w+day|tonight|tomorrow|weeks?|months?|days?|year|\d{1,2}(?:st|nd|rd|th)|\d{4}-\d{2}-\d{2}"
                r"|" + _MONTH + r")\b", re.I)


def _with_day(row, R):
    """The proposal with the day it comes back or is due, when its sentence names one. What is ruled out only
    until a day is put off, not turned down."""
    if row.get("due") or not HAS_DAY.search(row["quote"]) or row["status"] in ("done", "authorized"):
        return row
    try:
        day = R._due().read_due(row["quote"], R._today(), "deferred" if row["status"] == "rejected" else row["status"])
    except Exception:
        return row
    if not day:
        return row
    return dict(row, due=day.isoformat(), status="deferred" if row["status"] == "rejected" else row["status"])


def _store_rows(store, rows, digest, R, today=True):
    """Add proposals to the store, numbered, and return them as stored. today: the user said them just now."""
    rows = [_with_day(row, R) for row in rows] if today else rows
    stamp = _now().isoformat().replace("+00:00", "Z")
    rows = [dict(row, id="P%d" % (store["next"] + n), session=digest, at=stamp, state="pending")
            for n, row in enumerate(rows)]
    store["next"] += len(rows)
    store["proposals"].extend(rows)
    return rows


def _from_messages(texts, record, R, known):
    """The latest MAX_SAID proposals of several messages, each sentence once; known gains them all."""
    rows = []
    for text in texts:
        for row in candidates(text, record, R, known):
            if row["kind"] != "goal":
                known.add(fingerprint(row["quote"], R))
                rows.append(row)
    return rows[-MAX_SAID:]


MIDTURN_HEAD = "rumbo: the user typed this while you worked, and the record does not have it yet (their exact words):"


def midturn_lines(args, payload, record, R, script, texts, mark):
    """Lines for the write hook: proposals from what the user typed while the agent worked."""
    store = load_store(args.record, R)
    digest = session_digest(payload.get("session_id"))
    rows = _store_rows(store, _from_messages(texts, record, R, _known(store, digest, R)), digest, R)
    if rows:
        save_store(args.record, store)
    R.mark_midturn(payload.get("session_id"), mark)
    return [MIDTURN_HEAD] + [_line(row, R) for row in rows] + [_hint(rows, args, script)] if rows else []


def _hint(rows, args, script):
    several = SEVERAL_HINT % (rows[0]["id"], rows[-1]["id"]) if len(rows) > 1 else ""
    return ADD_HINT % (script, args.record, several)


def _begun_today(transcript, R):
    """Whether the transcript's first dated entry is from today, so that its "Friday" is this week's."""
    with open(transcript, encoding="utf-8", errors="replace") as handle:
        for line in itertools.islice(handle, 20):
            found = re.search(r'"timestamp"\s*:\s*"([^"]+)"', line)
            if found:
                try:
                    said = datetime.datetime.fromisoformat(found.group(1).replace("Z", "+00:00"))
                except ValueError:
                    return False
                return said.astimezone().date() == R._today()
    return False


def _picked(words, number):
    status = (classify(words) or ("", "commitment"))[1]
    return {"id": "I%d" % number, "text": words, "quote": words,
            "status": status if status in ("rejected", "deferred", "preference") else "commitment"}


FACT_JOIN = _lazy(r",\s+(?:and |but )?|\s+and\s+(?=(?:we|the|it|they|i)\b)", re.I)
FACT_VERB = _lazy(r"\b(?:is|are|was|will|costs?|starts?|begins?|ends?|meets?|opens?|closes?|runs?|takes?|has|have|holds?|brings?|pays?|gets?|goes?|comes?|lives?|listens?|sits?|uses?|stores?)\b", re.I)


def _fact_parts(line, R):
    """"The weekend is 17 April, the fee is 45 dollars, and we meet at the lodge" as three facts, so that a later
    change replaces one of them. A part without a verb of its own keeps the sentence whole."""
    parts = [part.strip() for part in FACT_JOIN.split(line)] if R.FACTS.search(line) else []
    if len(parts) < 2 or len(parts) > 6 or any(len(part.split()) < 3 or not FACT_VERB.search(part) for part in parts):
        return [line]
    return parts


def _as_written(line, messages):
    """The user's own spelling of a line that the agent cut out of a sentence: "The fee is 45 dollars." for "..., the
    fee is 45 dollars, and ...". The Stop gate looks for the exact words."""
    words = line.rstrip(".,; ").split()
    found = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)", re.I) if len(words) >= 3 else None
    match = next((match for match in map(found.search, reversed(messages)) if match), None) if found else None
    return match.group(0) if match else line


def picked_lines(record, transcript, R):
    """The record with an item for each line of a quote that gives rules in place of a goal, or None.

    An agent asked for the user's words often hands over their rules, one per line, as the words for the goal. No
    message holds the lot, and as a goal none of them is a decision. Each line must stand in a message of theirs."""
    if not stat.S_ISREG(os.stat(transcript).st_mode):
        return None
    messages = [message for message in R.user_messages(transcript) or [] if message.strip()]
    folded = [R._fold(message) for message in messages]
    whole = record["objective"]["quote"]
    opening = next((sentence for message in messages for sentence, _listed, _ruled in typed_rows(message, R)
                    if len(sentence.split()) >= 4), None)
    if not messages or not opening:
        return None
    # Line breaks that the message does not have are the agent's: it listed sentences that stand side by side.
    listed = "\n" in whole.strip() and not any(whole.strip() in message.replace("\r\n", "\n") for message in messages)
    if not listed and any(R._quote_in(R._fold(whole), message) for message in folded):
        # One piece of a message is the goal, unless it is a rule: "Dates like 29 Dec in everything I read."
        kind = (classify(whole) or ("",))[0]
        if "\n" in whole.strip() or len(whole) > 400 or kind == "goal" or R._fold(opening) in R._fold(whole) \
                or R._fold(whole) in R._fold(opening) or not (
                    classify(whole) or R.MAYBE_SETTLED.search(whole) or R.FACTS.search(whole)):
            return None
        return dict(record, objective=dict(record["objective"], quote=opening), items=[
            _picked(part, number) for number, part in enumerate(_fact_parts(whole.strip(), R), 1)])
    lines = [LIST_MARK.sub("", line.strip()).strip(" \"\u201c\u201d") for line in whole.split("\n")]
    lines = [line if any(R._quote_in(R._fold(line), message) for message in folded) else _as_written(line, messages)
             for line in lines]
    lines = list(dict.fromkeys(line for line in lines if line))
    if not 2 <= len(lines) <= MAX_FROM_LIST or any(
            len(line) > 400 or not any(R._quote_in(R._fold(line), message) for message in folded) for line in lines):
        return None
    goal = next((line for line in lines if (classify(line) or ("",))[0] == "goal"), None) or opening
    items = []
    for line in lines:
        if R._quote_in(R._fold(line), R._fold(goal)) or R._quote_in(R._fold(goal), R._fold(line)):
            continue
        for part in _fact_parts(line, R):
            items.append(_picked(part, len(items) + 1))
    return dict(record, objective=dict(record["objective"], quote=goal), items=items) if items else None


def said_lines(args, record, R, script):
    """Lines for init: the decisions in this session's messages so far, which no prompt hook run could store
    because there was no record. The latest MAX_SAID of them when there are more."""
    if not stat.S_ISREG(os.stat(args.transcript).st_mode):
        return []
    # An objective that quotes the whole brief would count as holding each rule in it; only the goal sentence does.
    goal = R._fold(record["objective"]["quote"])
    blank = dict(record, objective={"text": "", "quote": ""})
    store = load_store(args.record, R)
    known = set(store["dismissed"]) | (set() if _is_a_decision(record["objective"]["quote"]) else {fingerprint(goal, R)})
    # Marked before the read: what the user types from here on is still new to the hooks.
    session = os.path.splitext(os.path.basename(args.transcript))[0]
    mark = R.midturn_messages({"session_id": session, "transcript_path": args.transcript})[1]
    rows = _from_messages(R.user_messages(args.transcript) or [], blank, R, known)
    R.mark_midturn(session, mark)
    if not rows:
        return []
    # A transcript is named for its session, so after a compaction the prompt hook finds these again.
    rows = _store_rows(store, rows, session_digest(session), R, today=_begun_today(args.transcript, R))
    save_store(args.record, store)
    return ["rumbo: record started. The user's messages so far may hold these decisions (their exact words):"] + \
        [_line(row, R) for row in rows] + [_hint(rows, args, script)]


# ---------------------------------------------------------------- commands


class _RawNumber(str):
    """A JSON float token kept as written, so rewriting the record never changes a number."""


def _dump_preserving(record, indent=2):
    tokens = []

    def swap(value):
        if isinstance(value, _RawNumber):
            tokens.append(str(value))
            return "@@rumbo-number-%d@@" % (len(tokens) - 1)
        if isinstance(value, dict):
            return {key: swap(item) for key, item in value.items()}
        if isinstance(value, list):
            return [swap(item) for item in value]
        return value

    text = json.dumps(swap(record), indent=indent, ensure_ascii=False)
    for index, token in enumerate(tokens):
        text = text.replace('"@@rumbo-number-%d@@"' % index, token, 1)
    return text + "\n"


def _next_item_id(items):
    numbers = [int(m.group(1)) for item in items for m in [re.fullmatch(r"I(\d+)", str(item.get("id")))] if m]
    used = {item.get("id") for item in items}
    n = max(numbers, default=0) + 1
    while "I%d" % n in used:
        n += 1
    return "I%d" % n


def replace_record(record_path, digest, text, R):
    """Write text over the record unless its bytes no longer have digest; None or (exit_code, message)."""
    import tempfile
    target = os.path.realpath(record_path)
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".record-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(temp, stat.S_IMODE(os.stat(target).st_mode))
        if hashlib.sha256(R._read_record_bytes(record_path)).hexdigest() != digest:
            os.unlink(temp)
            return 2, "RECORD_CHANGED: the record changed while this command ran; run it again"
        os.replace(temp, target)
    except OSError as error:
        try:
            os.unlink(temp)
        except OSError:
            pass
        return 2, str(error)
    return None


def append_item(record_path, build, R):
    """Append build(record), an item or a list of them, to items, validated, without changing any other byte's meaning.

    Returns (what build returned, None) or (None, (exit_code, message)). Refuses when the record changed
    while it was being read (exit 2), or when the result does not validate (exit 1).
    """
    try:
        raw = R._read_record_bytes(record_path)
    except R.LoadError as error:
        return None, (2, error.code)
    digest = hashlib.sha256(raw).hexdigest()
    try:
        record = R._loads(raw.decode("utf-8"), parse_float=_RawNumber)
    except (UnicodeDecodeError, ValueError):
        return None, (2, "RECORD_UNREADABLE")
    if R.validate_record(R._decode_record(raw)):
        return None, (1, "RECORD_INVALID: run record.py validate and fix the record first")
    item = build(record)
    if isinstance(item, tuple):
        return None, item
    if record.get("items") is None:
        record["items"] = []
    record["items"].extend(item if isinstance(item, list) else [item])
    text = _dump_preserving(record)
    faults = R.validate_record(R._decode_record(text.encode("utf-8")))
    if faults:
        return None, (1, "\n".join(faults[:5]))
    problem = replace_record(record_path, digest, text, R)
    if problem:
        return None, problem
    return item, None


def settle_lapses(record_path, store, R):
    """Lapse what is due and save it; a read-only store still answers, and the next show saves it."""
    if lapse(store, R):
        try:
            save_store(record_path, store)
        except OSError:
            pass


PROPOSAL_IDS = _lazy(r"P(\d+)(?:-P?(\d+))?", re.I)


def proposal_ids(values):
    """["P1,P4-P6"] as ["P1", "P4", "P5", "P6"], or None when a part is no id or range."""
    ids = []
    for part in ",".join(values).replace(" ", ",").split(","):
        if not part:
            continue
        match = PROPOSAL_IDS.fullmatch(part)
        if not match or len(part) > 24:
            return None
        first, last = int(match[1]), int(match[2] or match[1])
        if not 0 <= last - first < MAX_STORE:
            return None
        ids.extend("P%d" % n for n in range(first, last + 1))
    return list(dict.fromkeys(ids)) or None


def own_words(quote):
    """The user's sentence as an item's text: without emphasis marks, line breaks and its final period."""
    text = " ".join(EMPHASIS.sub("", quote).split())
    return text[:-1] if text.endswith(".") and not text.endswith("..") else text


def _item_text(row, quote):
    """The text of an item recorded without one: the user's words, and for a short answer the question before them."""
    words = own_words(row.get("picked") or quote)
    if row.get("answers") and len(quote.split()) <= ANSWER_WORDS:
        question = SENTENCE_BREAK.split(row["answers"].strip())
        # "The tests pass. Should I merge?" is kept from its question on; "I'd pick A. OK?" is kept whole.
        return "%s %s" % (question[-1] if len(question[-1].split()) > 2 else row["answers"].strip(), words)
    return words


def _add_rows(args, R):
    """(store, the proposals or [None] for words from stdin, None) or (None, None, exit code)."""
    ids = proposal_ids(args.from_id)
    if ids is None:
        print("PROPOSAL_NOT_PENDING: pass ids such as P3, P1,P4 or P2-P6 (record.py pending lists them)")
        return None, None, 1
    try:
        store = load_store(args.record, R)
    except (OSError, ValueError):
        print("PENDING_UNREADABLE", file=sys.stderr)
        return None, None, 2
    settle_lapses(args.record, store, R)
    pending = {r.get("id"): r for r in store["proposals"] if r.get("state") == "pending" and r.get("quote")}
    missing = [pid for pid in ids if pid not in pending]
    if missing:
        many = len(missing) > 1
        print("PROPOSAL_NOT_PENDING: %s %s (record.py pending lists them)%s" % (
            ", ".join(missing), "are not pending proposals" if many else "is not a pending proposal",
            "; nothing was recorded" if len(ids) > 1 else ""))
        return None, None, 1
    if len(ids) > 1:
        single = [flag for flag, value in (("--text", args.text), ("--id", args.id), ("--due", args.due), ("--replaces", args.replaces)) if value]
        if single:
            print("ADD_ONE_AT_A_TIME: %s belong%s to one proposal; add that one by itself" % (
                ", ".join(single), "s" if len(single) == 1 else ""))
            return None, None, 1
    return store, [pending[pid] for pid in ids], None


REPLACES_SAID = _lazy(r"\s*[(\[]?\breplac(?:es|ing) (?:(I\d+)\b)?[^.\[\]]*[)\].]*\s*$", re.I)


def cmd_add(args, R):
    store = None
    if args.from_id:
        store, rows, code = _add_rows(args, R)
        if code is not None:
            return code
        quotes = [row["quote"] for row in rows]
    else:
        quote = sys.stdin.read()
        if quote.endswith("\n"):
            quote = quote[:-1]
        if not quote.strip():
            print("RECORD_EMPTY_FIELD: quote from stdin was empty")
            return 1
        if not args.text:
            print("RECORD_EMPTY_FIELD: pass --text, what it decides in your words")
            return 1
        rows, quotes = [None], [quote]
    if (args.status or (rows[0] or {}).get("status")) not in R.STATUSES:
        print("RECORD_BAD_STATUS: pass --status, one of %s" % ", ".join(R.STATUSES))
        return 1
    if args.id and not ITEM_ID.fullmatch(args.id):
        print("RECORD_BAD_ID: --id is a letter, then up to 31 letters, digits, '.', '_' or '-'")
        return 1

    # "The fee is 40 dollars (replaces I2)": agents say it in the text, and the old item would stay in force.
    changes = (rows[0] or {}).get("changes") or []
    named = REPLACES_SAID.search(args.text or "") if changes and not args.replaces else None
    if named and (named.group(1) in changes or not named.group(1) and len(changes) == 1):
        args.replaces = [named.group(1) or changes[0]]
        args.text = args.text[:named.start()].rstrip(" ,;") or args.text

    def build(record):
        taken, items = list(record.get("items") or []), []
        for row, quote in zip(rows, quotes):
            status = args.status or row["status"]
            if not args.text and not args.status and status == "rejected" and R.NEGATION.match(quote.strip("*_ ")):
                status = "commitment"  # in the user's words "Don't use X" is kept, where "[rejected] X" turns X down
            item = {"id": args.id or _next_item_id(taken), "text": args.text or _item_text(row, quote), "quote": quote,
                    "status": status}
            scope = args.scope or (row or {}).get("scope")
            if scope:
                item["scope"] = scope
            day = args.due or (row or {}).get("due")
            if day and day != "none":
                item["due"] = day
            if args.replaces:
                given = args.replaces if isinstance(args.replaces, list) else [args.replaces]
                item["replaces"] = list(dict.fromkeys(part.strip() for value in given
                                                      for part in value.split(",") if part.strip()))
            items.append(item)
            taken.append(item)
        return items

    items, problem = append_item(args.record, build, R)
    if problem:
        code, message = problem
        print(message, file=sys.stderr if code == 2 else sys.stdout)
        return code
    if store is not None:
        for row, item in zip(rows, items):
            row["state"] = "recorded:%s" % item["id"]
        try:
            save_store(args.record, store)
        except OSError:
            pass
        _heard_before(args.record, rows, items, R)
    for row, item in zip(rows, items):
        line = "RECORDED %s [%s] %s" % (item["id"], item["status"], item["text"])
        if item.get("scope"):
            line += " (scope: %s)" % item["scope"]
        if item.get("due"):
            line += " (%s %s)" % ("until" if item["status"] == "deferred" else "due", item["due"])
        if item.get("replaces"):
            line += " replaces %s" % ", ".join(item["replaces"])
        elif (row or {}).get("changes"):
            line += " (it may change %s; if it does, list that id in this item's replaces)" % ", ".join(row["changes"])
        print(line)
        ruled_out = _ruled_out(item, R)
        if ruled_out:
            print(ruled_out % (args.record, item["id"]))
        left = _left_behind(args.record, item, R) if item.get("replaces") else None
        if left:
            print(left)
    return 0


def _left_behind(path, item, R):
    """The files that still have the wording of what this item replaces, as a line for the agent, or None."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        try:
            import stale
        finally:
            sys.path.pop(0)
        old = "\n".join(row["quote"] for row in R.load_record(path)["items"] if row["id"] in item["replaces"])
        return stale.note(path, old, item["quote"], _reversal())
    except Exception:
        return None


def _heard_before(path, rows, items, R):
    """The prompt hook read a proposal's words in the user's own message. When that was in an earlier session, the Stop
    gate cannot find them in this one's, so they are entered with the quotes that earlier sessions verified."""
    ids = {item["id"]: row for row, item in zip(rows, items) if row.get("carried")}
    if not ids:
        return
    try:
        record = R.load_record(path)
        ledger = R._read_ledger(path)
        if ledger is None:
            return
        for index, item in enumerate(record["items"]):
            row = ids.get(item["id"])
            if row is None or item["quote"] != row["quote"]:
                continue
            place = "items[%d].quote" % index
            for key in R._fingerprints(record, place) + (R._words_key(record, place),):
                ledger.setdefault(key, {"session": row.get("said_in") or "", "seen": row["at"][:10]})
        R._write_ledger(path, ledger)
    except Exception:
        return


def _ruled_out(item, R):
    """How to have exact text that this item's words rule out held by the hooks, or None."""
    try:
        import shlex
        rules = R._forbids()
        texts = rules.suggestions(item["quote"]) if item["status"] not in rules.NOT_IN_FORCE else []
    except Exception:
        return None
    if not texts:
        return None
    return ('  It seems to rule out exact text. If so, have a write or command with it held first: python3 "%s" never '
            '--record "%%s" %%s %s' % (os.path.abspath(R.__file__), " ".join(map(shlex.quote, texts)).replace("%", "%%")))


def cmd_pending(args, R):
    try:
        store = load_store(args.record, R)
    except (OSError, ValueError):
        print("PENDING_UNREADABLE", file=sys.stderr)
        return 2
    settle_lapses(args.record, store, R)
    if args.stats:
        from collections import Counter
        states = Counter((r.get("state") or "").split(":")[0] for r in store["proposals"])
        kinds = Counter(r.get("kind") for r in store["proposals"])
        print(json.dumps({"states": states, "kinds": kinds, "dismissed_fingerprints": len(store["dismissed"])},
                         sort_keys=True))
        return 0
    rows = [r for r in store["proposals"] if args.all or r.get("state") == "pending"]
    for r in rows:
        print(_line(r, R, state=True))
    if not rows:
        print("No pending proposals.")
    return 0


def cmd_dismiss(args, R):
    try:
        store = load_store(args.record, R)
    except (OSError, ValueError):
        print("PENDING_UNREADABLE", file=sys.stderr)
        return 2
    missing, dismissed = [], []
    for pid in args.ids:
        row = next((r for r in store["proposals"] if r.get("id") == pid and r.get("state") == "pending"), None)
        if row is None:
            missing.append(pid)
            continue
        store["dismissed"].append(answer_fingerprint(row["quote"], row.get("answers"), R))
        dismissed.append("DISMISSED %s %s: it will not be proposed again" % (pid, R._display_json(row["quote"])))
        forget(row, "dismissed")
    save_store(args.record, store)
    for line in dismissed:
        print(line)
    if missing:
        print("PROPOSAL_NOT_PENDING: %s" % ", ".join(missing))
        return 1
    return 0
