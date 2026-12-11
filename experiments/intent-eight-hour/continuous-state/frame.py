"""Construct the preregistered SGD dialogue frame and matched input views."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import re
import unicodedata

HERE = Path(__file__).resolve().parent
SOURCE = json.loads((HERE.parent / "dialogue-confirmations/sources.json").read_bytes())
STRATA = ("replaced", "cleared", "introduced", "retained", "absent")
STOPWORDS = set("a an and as at be by for from in is it of on or that the this to which with requested user what current".split())


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


def state(frame):
    return {k: tuple(v) for k, v in frame["state"]["slot_values"].items() if v}


def kind(previous, current):
    if not current:
        return "cleared" if previous else "absent"
    if not previous:
        return "introduced"
    return "retained" if {tuple(words(v)) for v in previous} & {tuple(words(v)) for v in current} else "replaced"


def checked_file(cache, name):
    spec = SOURCE["files"][name]
    data = (cache / name).read_bytes()
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    if len(data) != spec["bytes"] or blob != spec["git_blob"]:
        raise ValueError(f"Source input differs: {name}")
    return json.loads(data)


class Frame:
    def __init__(self, cache, phase):
        self.phase = phase
        self.schema = {
            service["service_name"]: {s["name"]: s["description"] for s in service["slots"]}
            for service in checked_file(cache, f"{phase}/schema.json")
        }
        turns_by_dialogue = {}
        donors = defaultdict(list)
        strata = defaultdict(list)
        for path in sorted(SOURCE["files"]):
            if not path.startswith(f"{phase}/dialogues_"):
                continue
            for dialogue in checked_file(cache, path):
                did = dialogue["dialogue_id"]
                if did in turns_by_dialogue:
                    raise ValueError(f"Duplicate dialogue ID {did}")
                turns = [(turn["speaker"], turn["utterance"]) for turn in dialogue["turns"]]
                turns_by_dialogue[did] = turns
                prior = {}
                for index, turn in enumerate(dialogue["turns"]):
                    for f in turn["frames"]:
                        service = f["service"]
                        if turn["speaker"] == "SYSTEM":
                            donors[service].append((did, index))
                            continue
                        if turn["speaker"] != "USER":
                            raise ValueError("Unknown speaker")
                        old, new = prior.get(service, {}), state(f)
                        prior[service] = new
                        bins = defaultdict(list)
                        for slot in self.schema[service]:
                            k = kind(old.get(slot, ()), new.get(slot, ()))
                            uid = "|".join((phase, did, str(index), service, slot))
                            bins[k].append((sha("select-slot-v1|" + uid), uid, slot))
                        for k, options in bins.items():
                            _, uid, slot = min(options)
                            unit = (uid, did, index, service, slot, k, old.get(slot, ()), new.get(slot, ()))
                            strata[k].append((sha("order-slot-v1|" + uid), unit))
        self.turns = turns_by_dialogue
        self.donors = donors
        self.counts = {k: len(strata[k]) for k in STRATA}
        self.units = []
        ordered = {k: [u for _, u in sorted(strata[k])] for k in STRATA}
        for pos in range(max(self.counts.values())):
            self.units.extend(ordered[k][pos] for k in STRATA if pos < len(ordered[k]))
        if len({u[0] for u in self.units}) != len(self.units):
            raise ValueError("Case identifiers are not unique")

    def build(self, unit):
        uid, did, idx, service, slot, _, _, _ = unit
        turns = self.turns[did][:idx + 1]
        description = self.schema[service][slot]
        question = f"What is the user's current {slot.replace('_', ' ')} ({description})?"
        target = set(words(slot + " " + description)) - STOPWORDS
        now = [turns[-1]]
        preceding = turns[-2:] if len(turns) >= 2 and turns[-2][0] == "SYSTEM" else now
        recent = turns[-6:]
        scored = []
        cutoff = len(turns) - len(preceding)
        for end in range(cutoff):
            if turns[end][0] != "USER":
                continue
            start = end - 1 if end and turns[end - 1][0] == "SYSTEM" else end
            content = set(words(" ".join(t[1] for t in turns[start:end + 1])))
            overlap = len(target & content)
            if overlap:
                scored.append((overlap, end, start))
        selected = []
        for _, end, start in sorted(sorted(scored, reverse=True)[:2], key=lambda t:t[1]):
            selected.extend(turns[start:end + 1])
        pool = self.donors[service]
        first = int(sha("same-service-donor-v1|" + uid)[:16], 16) % len(pool)
        for offset in range(len(pool)):
            donor, turn = pool[(first + offset) % len(pool)]
            if donor != did:
                wrong = [self.turns[donor][turn], *now]
                break
        else:
            raise ValueError("No system turn in a different dialogue of this service")
        return question, {"current": now, "preceding": preceding, "recent": recent,
                          "user_only": [t for t in recent if t[0] == "USER"],
                          "selected": selected + preceding, "wrong_preceding": wrong}


def metrics(answer, aliases):
    if not aliases:
        return not answer, float(not answer)
    candidate = words(answer)
    if not candidate:
        return False, 0.0
    exact, best = False, 0.0
    bag = Counter(candidate)
    for alias in aliases:
        gold = words(alias)
        exact |= candidate == gold
        common = sum((bag & Counter(gold)).values())
        best = max(best, 2 * common / (len(gold) + len(candidate)))
    return exact, best
