"""Closed English selection grammar. All arms get the same spoken turns."""
import re
from dataclasses import dataclass


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def contains(text, phrase):
    return f" {phrase} " in f" {text} "


def spoken(entry):
    content = entry["message"]["content"]
    if isinstance(content, str):
        return content
    return "\n".join(block["text"] for block in content if block["type"] == "text")


@dataclass(frozen=True)
class Menu:
    uid: str
    title: str
    choices: tuple


def menu_from(entry):
    if entry["type"] != "assistant":
        return None
    lines = spoken(entry).strip().splitlines()
    if len(lines) < 3 or not lines[0].endswith(":"):
        return None
    choices = []
    for line in lines[1:]:
        match = re.fullmatch(r"\s*(?:\d+[.)]|[-*•])\s+(.+?)\s*", line)
        if not match:
            return None
        choices.append(match.group(1))
    return Menu(entry["uuid"], normalized(lines[0]), tuple(choices))


WORD_INDEX = {"one": 0, "two": 1, "three": 2, "four": 3}
POSITION = {"first": 0, "top": 0, "1st": 0, "second": 1, "2nd": 1,
            "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "last": -1,
            "bottom": -1, "penultimate": -2, "former": "former",
            "latter": "latter", "middle": "middle"}
DEFER = re.compile(r"\b(?:not|don t|haven t|undecided|unsure|neither|maybe|if|undecided|might)\b")


def positions(utterance):
    values = {POSITION[word] for word in utterance.split() if word in POSITION}
    for match in re.finditer(r"\b(?:option|number|item|choice) (one|two|three|four|[1-9])\b",
                             utterance):
        word = match.group(1)
        values.add(int(word) - 1 if word.isdigit() else WORD_INDEX[word])
    return values


def selected(menu, utterance, selectors):
    named = {choice for choice in menu.choices if contains(utterance, normalized(choice))}
    if not selectors:
        return next(iter(named)) if len(named) == 1 else None
    if len(selectors) != 1:
        return None
    pos = next(iter(selectors))
    size = len(menu.choices)
    if pos in ("former", "latter"):
        if size != 2:
            return None
        pos = int(pos == "latter")
    elif pos == "middle":
        if size % 2 == 0:
            return None
        pos = size // 2
    if not -size <= pos < size:
        return None
    choice = menu.choices[pos]
    return choice if not named or named == {choice} else None


def resolve(turns, reply_to, arm):
    """Return the literal chosen label and possible supporting menu UUIDs."""
    assert arm in {"latest", "consensus", "reply_bound"}
    final = turns[-1]
    menus = [menu for entry in turns[:-1] if (menu := menu_from(entry))]
    quote = spoken(final)
    utterance = normalized(quote)
    if final["type"] != "user" or not menus or DEFER.search(utterance) or "?" in quote:
        return None, []
    named = [menu for menu in menus if contains(utterance, menu.title)]
    if named:
        menus = named
    elif arm == "reply_bound" and reply_to is not None:
        menus = [menu for menu in menus if menu.uid == reply_to]
        if len(menus) != 1:
            return None, []
    elif arm == "latest":
        menus = menus[-1:]
    selectors = positions(utterance)
    found = [selected(menu, utterance, selectors) for menu in menus]
    if not selectors:
        # A full option name can itself determine the referent across the menus.
        supported = [(menu, value) for menu, value in zip(menus, found) if value is not None]
        if len({value for _, value in supported}) == 1:
            return supported[0][1], [menu.uid for menu, _ in supported]
    if len(set(found)) == 1 and found[0] is not None:
        return found[0], [menu.uid for menu in menus]
    return None, []
