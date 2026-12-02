"""Extract direct named event fields from Microsoft's original, named Lispress."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha1, sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
import json
import re

COMMIT = "bbd16fe69687b1052a7b5937ee7d20b641f2e642"
BLOBS = {"train": "468c9b4612ea35cf2f79b278ae5683669da97f23",
         "valid": "006c95c6b1b210cc2f986dc85a2e7b685133f82c"}
FIELDS = ("attendees", "duration", "end", "isAllDay", "location", "showAs", "start", "subject")
INTENSIONS = {"UpdateEventIntensionConstraint": "revise_update",
              "QueryEventIntensionConstraint": "revise_query",
              "Constraint[Constraint[Event]]": "revise_unspecified"}
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|#|[^\s()"#]+')

def parse(text):
    """Named Lispress uses #(...) typed literals, Lisp lists and quoted strings."""
    tokens = iter(TOKEN.findall(text))
    def read(token):
        if token == "#":
            return ["#", read(next(tokens))]
        if token == "(":
            out = []
            for token in tokens:
                if token == ")":
                    return out
                out.append(read(token))
            raise ValueError("unclosed expression")
        if token == ")":
            raise ValueError("extra close")
        return token
    result = read(next(tokens))
    if next(tokens, None) is not None:
        raise ValueError("trailing input")
    return result

def head(node):
    return node[0] if isinstance(node, list) and node and isinstance(node[0], str) else None

def args(node):
    """Return direct named arguments; reject mixed, repeated or positional arguments."""
    if not isinstance(node, list) or not node or len(node) % 2 == 0:
        return {}
    names = node[1::2]
    if any(not isinstance(n, str) or not n.startswith(":") for n in names):
        return {}
    if len(set(names)) != len(names):
        return {}
    return {n[1:]: v for n, v in zip(names, node[2::2])}

def expand(node, env):
    if isinstance(node, str):
        return env.get(node, node)
    if head(node) == "let" and len(node) == 3 and isinstance(node[1], list):
        bindings = node[1]
        if len(bindings) % 2 or any(not isinstance(k, str) for k in bindings[::2]):
            raise ValueError("invalid let")
        local = dict(env)
        for name, value in zip(bindings[::2], bindings[1::2]):
            local[name] = expand(value, local)
        return expand(node[2], local)
    return [expand(x, env) for x in node]

def locator_fields(node):
    """Lower bound: only explicit keys on Constraint[Event] within locator branches."""
    if not isinstance(node, list):
        return set()
    found = set(args(node)) & set(FIELDS) if head(node) == "Constraint[Event]" else set()
    for child in node[1:]:
        found.update(locator_fields(child))
    return found

def project(text):
    tree = expand(parse(text), {})
    output = args(tree).get("output")
    if head(tree) != "Yield":
        return "unsupported_outer", None
    if head(output) == "UpdateCommitEventWrapper":
        preflight = args(output).get("event")
        if head(preflight) != "UpdatePreflightEventWrapper" or set(args(preflight)) != {"id", "update"}:
            return "unsupported_update", None
        role = "direct_update"
        target = args(preflight)["update"]
        locator = locator_fields(args(preflight)["id"])
    elif head(output) == "Execute":
        revise = args(output).get("intension")
        parts = args(revise)
        if head(revise) != "ReviseConstraint" or set(parts) != {"rootLocation", "oldLocation", "new"}:
            return "unsupported_revision", None
        old = parts["oldLocation"]
        if head(old) not in INTENSIONS or len(old) != 1:
            return "unsupported_old_location", None
        role = INTENSIONS[head(old)]
        target = parts["new"]
        locator = locator_fields(parts["rootLocation"]) | locator_fields(old)
    else:
        return "unsupported_outer", None
    if head(target) != "Constraint[Event]":
        return role + "/target_constructor", None
    keys = set(args(target))
    if not keys or not keys.issubset(FIELDS):
        return role + "/target_fields", None
    return "included_structure", (role, tuple(sorted(keys)), tuple(sorted(locator)))

@dataclass(frozen=True)
class Row:
    dialogue: str
    index: int
    role: str
    target: tuple
    locator: tuple
    oracle_status: str
    current: str
    history: str

def archive(cache, split):
    path = cache / (split + ".zip")
    name = split + ".dataflow_dialogues.jsonl"
    if not path.exists():
        url = ("https://raw.githubusercontent.com/microsoft/task_oriented_dialogue_as_dataflow_synthesis/"
               + COMMIT + "/datasets/SMCalFlow-2.0/" + name + ".zip")
        raw = urlopen(url, timeout=120).read()
    else:
        raw = path.read_bytes()
    git_hash = sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if git_hash != BLOBS[split]:
        raise ValueError("Unexpected upstream " + split + " archive")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return path, name, sha256(raw).hexdigest()

def load(cache, split):
    path, name, digest = archive(cache, split)
    reasons, roles = Counter(), Counter()
    rows, ids = [], set()
    with ZipFile(path) as z, z.open(name) as stream:
        for line in stream:
            dialogue = json.loads(line)
            did = dialogue["dialogue_id"]
            if did in ids:
                raise ValueError("duplicate dialogue")
            ids.add(did)
            turns = dialogue["turns"]
            for i, t in enumerate(turns):
                reasons["all_turns"] += 1
                if t["turn_index"] != i:
                    raise ValueError("turns out of order")
                if i == 0 or t["skip"]:
                    continue
                reasons["later_non_skipped"] += 1
                if not any(op in t["lispress"] for op in ("ReviseConstraint", "UpdatePreflightEventWrapper")):
                    continue
                reasons["candidate"] += 1
                original = t.get("tags", {}).get("original_lispress")
                if not original:
                    reasons["missing_original"] += 1
                    continue
                disposition, info = project(original)
                reasons[disposition] += 1
                if not info:
                    continue
                role, target, locator = info
                roles[role + "/structured"] += 1
                oracle = t.get("program_execution_oracle") or {}
                failed = oracle.get("has_exception") is not False
                refer_failed = oracle.get("refer_are_correct") is not True
                status = ("refer_unverified" if refer_failed else
                          "exception" if failed else "clean")
                roles[role + "/" + status] += 1
                roles[role + "/eligible"] += 1
                # The source row bundles the next response. It is never a feature.
                history = " ".join(" ".join(side + "_" + token for token in
                                re.findall(r"\b\w+\b", p[side+"_utterance"]["original_text"].lower()))
                                for p in turns[max(0, i-2):i] for side in ("user", "agent"))
                rows.append(Row(did, i, role, target, locator, status, t["user_utterance"]["original_text"], history))
    return rows, ids, {"archive_sha256": digest, "dialogues": len(ids),
                      "flow": dict(reasons), "roles": dict(roles)}

def sample_key(row):
    return sha256(f"scope-2026-12-02-1/{row.dialogue}/{row.index}".encode()).hexdigest()
