"""Which files of the project still say what a decision said before it was replaced.

Imported by capture.py, only when `add` records an item that replaces another. It reads, and never writes, text files below
the folder that holds .rumbo, and it names lines; whether one should change is for the agent to judge.
"""
import os
import re
import stat
import time

MAX_FILES, MAX_BYTES, MAX_SECONDS, MAX_NAMED = 3000, 300000, 1.5, 6
SKIP = {"node_modules", "vendor", "dist", "build", "target", "venv", "env", "__pycache__", "site-packages", "coverage"}
LINE = ("  These files still have the old one: %s. Bring them in line now, in this turn, and say so; leave a line that is right "
        "to tell of the old one.")


def _tokens(text, reversal):
    """{normalized word: as written} of the words that decide something."""
    out = {}
    for word in re.findall(r"[$\u20ac\u00a3]?\w[\w.+#/:-]*", text):
        for normal in reversal._words(word):
            out.setdefault(normal, word.strip(".,:-"))
    return out


def _tests(old, new, reversal):
    """[(what is gone, what has to stand beside it or None, the new wording or None)], as patterns."""
    # One fact of several: "We meet at the south gate, the north lot is closed" gives up the north gate.
    pairs = [(was[3], now[3]) for was in reversal._facts(old) for now in reversal._facts(new)
             if was[1] and now[1] and reversal._same_fact(now, was)]
    return [test for pair in pairs or [(old, new)] for test in _gone(*pair, reversal)]


def _gone(old, new, reversal):
    before, after = _tokens(old, reversal), _tokens(new, reversal)
    gone = [word for word in before if word not in after]
    if not gone or len(gone) > 6:
        return []
    first = re.match(r"\W*(\w+)", old)
    beside = [word for word in before if word not in gone and not reversal.VALUE.match(word)]
    out = []
    for word in gone:
        written = before[word]
        core = re.escape(written.lstrip("$\u20ac\u00a3"))
        if reversal.VALUE.match(word):
            unit = re.search(re.escape(written) + r"\s?(dollars?|euros?|pounds?|\w{2,})", old)
            near = beside + ([reversal._words(unit.group(1))[0]] if unit and reversal._words(unit.group(1)) else [])
            alone = re.search(r"[$\u20ac\u00a3]", written) or unit and re.match(r"dollar|euro|pound", unit.group(1))
            if alone:
                out.append((r"[$\u20ac\u00a3]\s?%s(?![\w.,]*\d)|(?<![\w.,$])%s\s?(?:dollars?|euros?|pounds?|usd|eur|gbp)\b" % (core, core), None))
            if re.search(r"\bport\s+" + core, old, re.I):  # http://localhost:8080
                out.append((r"(?<=:)%s(?!\d)" % core, None))
            if near:
                out.append((r"(?<![\w.,])%s(?![\w]|[.,]\d)" % core, near))
        elif reversal.PATH.match(word):
            out.append((r"(?<![\w.-])%s(?![\w-])" % core, None))
        elif len(word) >= 4 or written.isupper():
            # A name ("Postgres") says it by itself; "north" needs "trailhead" beside it.
            name = written[:1].isupper() and not (first and first.group(1) == written)
            if name or beside:
                out.append((r"(?<!\w)%s(?!\w)" % core, None if name else beside))
    fresh = [re.escape(after[word].lstrip("$\u20ac\u00a3")) for word in after if word not in before]
    now = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(fresh), re.I) if fresh else None
    return [(re.compile(gone_word, re.I), [re.compile(r"(?<!\w)%s" % re.escape(word), re.I) for word in near] if near else None, now)
            for gone_word, near in out]


def _files(root):
    count = 0
    for folder, folders, names in os.walk(root, followlinks=False):
        folders[:] = sorted(name for name in folders if not name.startswith(".") and name.lower() not in SKIP)
        for name in sorted(names):
            if name.startswith("."):
                continue
            count += 1
            if count > MAX_FILES:
                return
            yield os.path.join(folder, name)


def lines(record_path, old, new, reversal):
    """[(file relative to the project, [line numbers])] that have the old wording and not the new one."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(record_path)))
    if os.path.basename(os.path.dirname(os.path.abspath(record_path))) != ".rumbo" or root in ("/", os.path.expanduser("~")):
        return []
    tests = _tests(old, new, reversal)
    if not tests:
        return []
    found, end = [], time.monotonic() + MAX_SECONDS
    for path in _files(root):
        if time.monotonic() > end:
            break
        try:
            info = os.lstat(path)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
                continue
            with open(path, "rb") as handle:
                data = handle.read()
            if b"\0" in data[:4096]:
                continue
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        hits = [number for number, line in enumerate(text.split("\n"), 1) if len(line) < 5000
                and any(gone.search(line) and not (now and now.search(line)) and (near is None or any(word.search(line) for word in near)) for gone, near, now in tests)]
        if hits:
            found.append((os.path.relpath(path, root), hits))
    return found


def note(record_path, old, new, reversal):
    found = lines(record_path, old, new, reversal)
    if not found:
        return None
    named = ["%s (line%s %s)" % ("".join(char if char.isprintable() else "?" for char in name), "s" if len(hits) > 1 else "",
                                 ", ".join(map(str, hits[:4])) + (" ..." if len(hits) > 4 else "")) for name, hits in found[:MAX_NAMED]]
    return LINE % (", ".join(named) + (" and %d more" % (len(found) - MAX_NAMED) if len(found) > MAX_NAMED else ""))
