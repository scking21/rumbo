"""Read one observation on stdin. No data files, case IDs or keys are consumed."""
import json
import re
import sys
from collections import deque
from dataclasses import dataclass

NONE = "NONE"
UNKNOWN = "UNRESOLVED"


def mentions(text, catalog):
    occurrences = []
    for option in catalog:
        for matched in re.finditer(r"(?<!\w)" + re.escape(option) + r"(?!\w)", text, flags=re.I):
            occurrences.append((matched.start(), option))
    return [option for _, option in sorted(occurrences)]


def scenario_name(text):
    matches = re.findall(r"\b([a-z][a-z-]*) (?:scenario|case|version)\b", text)
    generic = {"the", "a", "this", "that", "outer", "inner", "current", "other", "one", "each"}
    return next((word for word in matches if word not in generic), None)


@dataclass
class Turn:
    event: str
    option: str | None
    name: str | None
    reference: str


def decode(text, catalog):
    line = text.lower().replace("’", "'").strip()
    named = mentions(text, catalog)
    option = named[-1] if named else None
    reference = "recent"
    if re.search(r"\b(either|one of (those|the two)|whichever)\b", line):
        reference = "ambiguous"
    elif re.search(r"\bouter\b", line):
        reference = "outer"
    name = scenario_name(line)
    if re.match(r"(what if\b|suppose\b|just for the estimate\b|imagine\b)", line):
        event = "open"
    elif re.match(r"(back to the outer|close (this|that|the) (estimate|scenario)|end (this|that|the) (estimate|scenario))\b", line):
        event = "close"
    elif re.match(r"(let's adopt|adopt|make .+ (real|actual)|go with .+ for real)\b", line):
        event = "adopt"
    elif re.search(r"\b(on|in|into|for) (my |the |our )?(signed order|final booking|actual plan)\b", line):
        event = "adopt"
    elif re.match(r"(back to (the )?(actual|real)\b|end all estimates\b|for (the )?(actual|real)\b)", line):
        event = "return"
    elif re.match(r"(use|choose|book|switch to|keep|reserve|set|assign|put|let's use|go with)\b", line) and option:
        event = "set"
    else:
        event = "other"
    return Turn(event, option, name, reference)


@dataclass
class Frame:
    name: str | None
    value: str


class State:
    def __init__(self, mode):
        self.mode = mode
        self.actual = NONE
        self.depth = 0
        self.active = deque(maxlen=2)
        self.closed = deque(maxlen=2)
        self.last = None

    def focus(self):
        if self.mode == "frames":
            if self.depth:
                return self.active[-1] if self.active else None
            return self.closed[-1] if self.closed else None
        return self.last

    def resolve(self, turn):
        if turn.option is not None:
            return turn.option
        if self.mode == "filter" or turn.reference == "ambiguous":
            return UNKNOWN
        if turn.reference == "outer":
            if self.mode == "frames" and self.depth >= 2 and len(self.active) == self.depth:
                return self.active[0].value
            return UNKNOWN
        if turn.name:
            if self.mode == "frames":
                frames = [*reversed(self.active), *reversed(self.closed)]
            else:
                frames = [self.last] if self.last else []
            return next((item.value for item in frames if item.name == turn.name), UNKNOWN)
        frame = self.focus()
        return frame.value if frame and frame.value != NONE else UNKNOWN

    def close(self):
        if self.depth:
            self.depth -= 1
        if self.mode == "frames" and self.active:
            self.closed.append(self.active.pop())

    def consume(self, turn):
        if turn.event == "open":
            focus = self.focus()
            inherited = self.actual if self.depth == 0 else (focus.value if focus else UNKNOWN)
            self.depth += 1
            frame = Frame(turn.name, turn.option or inherited)
            if self.mode == "frames":
                self.active.append(frame)
            elif self.mode == "last_proposal":
                self.last = frame
        elif turn.event == "close":
            self.close()
        elif turn.event in {"return", "adopt"}:
            if turn.event == "adopt":
                self.actual = self.resolve(turn)
            elif turn.option is not None:
                self.actual = turn.option
            while self.depth:
                self.close()
        elif turn.event == "set":
            if self.depth == 0:
                self.actual = turn.option
            elif self.mode != "filter":
                frame = self.focus()
                if frame:
                    frame.value = turn.option


def predict(observation):
    turns = observation["user_turns"]
    catalog = observation["catalog"]
    named = [option for turn in turns for option in mentions(turn, catalog)]
    result = {"latest": named[-1] if named else NONE}
    events = [decode(turn, catalog) for turn in turns]
    for mode in ("filter", "last_proposal", "frames"):
        state = State(mode)
        for event in events:
            state.consume(event)
        result[mode] = state.actual
    return result


if __name__ == "__main__":
    print(json.dumps(predict(json.load(sys.stdin))))
