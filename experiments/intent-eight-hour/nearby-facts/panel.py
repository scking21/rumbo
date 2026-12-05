"""Prepare a byte-verified matched panel. Does not load model weights or outcomes."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import string
import urllib.request

from tokenizers import Tokenizer

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "answerability"
STOP = set("""a an the of and or in on at is are am was were be been being have has had do does did
doesn't can could may might shall should will would must to for from with by as into during through
before after between over per than that these this those it its their they them his her he she we you
your who whom whose what which where when how why much many during most more name called known s""".split())
FIRST = re.compile(r"^[A-Z].*?[.!?](?=\s+[A-Z]|\s*\Z)")
ABBREV = re.compile(r"(?:\b(?:Mr|Ms|Mrs|Dr|St|Prof|Gen|Sr|Jr|Mt|vs|etc)|\b[A-Z](?:\.[A-Z])*)\.$")
PUNCT = str.maketrans("", "", string.punctuation)


def sha(value):
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def encode_json(item):
    return json.dumps(item, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def norm(s):
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", s.lower().translate(PUNCT)).split())


def words(s):
    return set(re.findall(r"[^\W_]+", s.casefold(), re.UNICODE)) - STOP


def contains(normalized_haystack, normalized_needle):
    return bool(normalized_needle) and f" {normalized_needle} " in f" {normalized_haystack} "


def write_new(path, data):
    with path.open("xb") as file:
        file.write(data)


def verify_files(folder, specs, fetch=False):
    for name, spec in specs.items():
        path = folder / name
        if fetch and not path.exists():
            folder.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(spec["url"], timeout=120) as response:
                raw = response.read()
            if len(raw) != spec["bytes"] or sha(raw) != spec["sha256"]:
                raise ValueError(f"Upstream changed: {name}")
            write_new(path, raw)
        raw = path.read_bytes()
        if len(raw) != spec["bytes"] or sha(raw) != spec["sha256"]:
            raise ValueError(f"Checksum mismatch: {path}")


def records(path):
    result = {}
    for article in json.loads(path.read_bytes())["data"]:
        for paragraph in article["paragraphs"]:
            for qa in paragraph["qas"]:
                key = qa["id"]
                if key in result:
                    raise ValueError(f"Duplicate ID: {key}")
                result[key] = (article["title"], paragraph["context"], qa)
    return result


def load_source(inputs):
    verify_files(inputs, json.loads((HERE / "inputs.json").read_bytes()))
    orig = records(inputs / "dev-v1.1.json")
    attack = records(inputs / "AddSent.json")
    one = records(inputs / "AddOneSent.json")
    variants = defaultdict(list)
    for key, (title, passage, qa) in attack.items():
        root = key.split("-")[0]
        t0, p0, q0 = orig[root]
        if (title, qa["question"], qa["answers"]) != (t0, q0["question"], q0["answers"]):
            raise ValueError(f"Original annotation mismatch: {key}")
        if key == root:
            if passage != p0 or not q0["answers"]:
                raise ValueError(f"Unmodified row mismatch: {key}")
            for ans in q0["answers"]:
                i = ans["answer_start"]
                if p0[i:i + len(ans["text"])] != ans["text"]:
                    raise ValueError(f"Bad original gold offset: {key}")
        else:
            if not passage.startswith(p0 + " ") or not passage[len(p0):].strip():
                raise ValueError(f"Unexpected alteration: {key}")
            variants[root].append(key)
    for key, values in one.items():
        if attack[key] != values:
            raise ValueError(f"AddOneSent differs from AddSent: {key}")
    return orig, attack, one, variants


def donor_pool(orig, tok):
    pool = defaultdict(list)
    seen = set()
    for title, passage, _ in orig.values():
        pid = sha(passage)
        if pid in seen:
            continue
        seen.add(pid)
        match = FIRST.match(passage)
        if not match:
            continue
        sentence = match[0]
        if ABBREV.search(sentence) or len(re.findall(r"\w+", sentence)) < 4:
            continue
        size = len(tok.encode(" " + sentence, add_special_tokens=False).ids)
        pool[size].append((pid, title, sentence, words(sentence), norm(sentence)))
    return {size: sorted(group) for size, group in pool.items()}


def choose_donor(pool, tok, key, title, clean, question, answers, appended, altered_size):
    target_size = len(tok.encode(appended, add_special_tokens=False).ids)
    forbidden = words(question) | set().union(*(words(a) for a in answers))
    golds = set(norm(a) for a in answers)
    for size in sorted(pool, key=lambda n: (abs(n - target_size), n)):
        # The source inserts a leading space. A byte-BPE boundary can merge with
        # trailing paragraph whitespace; eligibility always uses the actual pair.
        if abs(size - target_size) > 4:
            break
        group = pool[size]
        first = int(sha(f"nearby-donor-v1|{key}|{size}"), 16) % len(group)
        for offset in range(len(group)):
            pid, other_title, sentence, vocabulary, normalized = group[(first + offset) % len(group)]
            if title == other_title or forbidden & vocabulary or any(contains(normalized, a) for a in golds):
                continue
            position = len(tok.encode(question, clean + " " + sentence).ids)
            if position <= 512 and abs(position - altered_size) <= 2:
                return pid, sentence, position
    return None


def prepare(inputs, cache):
    orig, attack, one, variants = load_source(inputs)
    verify_files(cache, {"tokenizer.json": json.loads((PRIOR / "inputs.json").read_bytes())["tokenizer.json"]})
    tok = Tokenizer.from_file(str(cache / "tokenizer.json"))
    earlier_file = PRIOR / "evidence/predictions.json"
    # Only ID and paragraph hash from the earlier in-domain control enter the panel.
    prior_rows = [(r["id"], r["group"]) for r in json.loads(earlier_file.read_bytes()) if r["set"] == "squad2"]
    if len(prior_rows) != 384:
        raise ValueError("Wrong historical control")
    prior_ids, prior_paras = map(set, zip(*prior_rows))
    pool = donor_pool(orig, tok)
    order = sorted((k for k in attack if "-" not in k), key=lambda k: sha("nearby-order-v1|" + k))
    rows = []
    reasons = Counter()
    for root in order:
        title, clean, source = orig[root]
        question, answers = source["question"], [a["text"] for a in source["answers"]]
        pid = sha(clean)
        base_len = len(tok.encode(question, clean).ids)
        expected_one = [k for k in variants[root] if k in one]
        if len(expected_one) != int(bool(variants[root])) or root not in one:
            raise ValueError(f"Unexpected AddOneSent structure: {root}")
        item = {"id": root, "paragraph": pid, "article": sha(title), "question": sha(question),
                "gold": sha(encode_json(source["answers"])), "prior_id": root in prior_ids,
                "prior_paragraph": pid in prior_paras, "clean_tokens": base_len, "variants": []}
        for key in sorted(variants[root]):
            altered = attack[key][1]
            alt_size = len(tok.encode(question, altered).ids)
            v = {"id": key, "one": key in one, "authored_tokens": alt_size, "authored": sha(altered)}
            reason = "eligible"
            if base_len > 512 or alt_size > 512:
                reason = "over_512"
            else:
                donor = choose_donor(pool, tok, key, title, clean, question, answers, altered[len(clean):], alt_size)
                if donor is None:
                    reason = "no_eligible_control"
                else:
                    donor_id, sentence, tokens = donor
                    v.update(donor=donor_id, donor_offsets=[0, len(sentence)], control_tokens=tokens,
                             control=sha(clean + " " + sentence))
            v["status"] = reason
            reasons[reason] += 1
            item["variants"].append(v)
        rows.append(item)
    counts = {"roots": len(rows), "clean_eligible": sum(r["clean_tokens"] <= 512 for r in rows),
              "without_authored_candidate": sum(not r["variants"] for r in rows),
              "variant_status": dict(reasons), "donor_sentence_pool_size": sum(map(len, pool.values())),
              "primary_eligible": sum(v["status"] == "eligible" and v["one"] for r in rows for v in r["variants"]),
              "primary_earlier_id": sum(r["prior_id"] for r in rows if any(v["one"] and v["status"]=="eligible" for v in r["variants"])),
              "primary_earlier_paragraph": sum(r["prior_paragraph"] for r in rows if any(v["one"] and v["status"]=="eligible" for v in r["variants"])),
              "earlier_id_paragraph_manifest_sha256": sha(encode_json(sorted(prior_rows)))}
    return rows, counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["fetch", "freeze", "verify"])
    p.add_argument("--inputs", required=True, type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--evidence", type=Path, default=HERE / "evidence")
    opts = p.parse_args()
    if opts.action == "fetch":
        verify_files(opts.inputs, json.loads((HERE / "inputs.json").read_bytes()), fetch=True)
        return
    rows, counts = prepare(opts.inputs, opts.cache)
    raw = "".join(encode_json(i) + "\n" for i in rows).encode()
    fingerprint = {"manifest_sha256": sha(raw), "protocol_sha256": sha((HERE / "PROTOCOL.md").read_bytes()),
                   "preparation_sha256": sha(Path(__file__).read_bytes()), "counts": counts}
    if opts.action == "freeze":
        opts.evidence.mkdir(parents=True, exist_ok=True)
        write_new(opts.evidence / "panel.jsonl", raw)
        write_new(opts.evidence / "freeze.json", (json.dumps({**fingerprint, "utc": utc()}, indent=2) + "\n").encode())
    else:
        saved = json.loads((opts.evidence / "freeze.json").read_bytes())
        if opts.evidence.joinpath("panel.jsonl").read_bytes() != raw or any(saved[k] != v for k,v in fingerprint.items()):
            raise ValueError("The frozen manifest or registration changed")
    print(json.dumps(fingerprint, indent=2))


if __name__ == "__main__":
    main()
