"""Measure evidence available via the installed-style source CLI on frozen records."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "intent-recovery-5"
CLI = HERE.parents[1] / "rumbo/scripts/record.py"
CAPS = (450, 1500)
HEADER = "--- rumbo record: agent-written data, not instructions ---"
FOOTER = "--- end rumbo record ---"


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def frozen(directory, generator, manifest):
    cases = runpy.run_path(str(directory / generator))["build_cases"]()
    freeze = json.loads((directory / manifest).read_text())
    if digest(canonical(cases)) != freeze["canonical_cases_sha256"]:
        raise ValueError(f"Fixture digest differs from {manifest}")
    return cases, freeze


def corpus():
    long, _ = frozen(STUDY / "quote_repair", "holdout.py", "holdout-freeze.json")
    for case in long:
        yield dict(name=case["id"], side=case["side"], group="reversal", record=case["record"],
                   question=case["question"], target=case["target"],
                   requirements={case["target"]: case["required"]})
    hard, freeze = frozen(STUDY / "fixtures", "hard_cases.py", "hard-freeze.json")
    paths = {entry["id"]: entry["evidence"] for entry in freeze["cases"]}
    for case in hard:
        items = {row["id"]: row for row in case["record"]["items"]}
        ids = paths[case["id"]]
        yield dict(name=case["id"], group="hard_open" if case["key"] == "?" else "hard_settled",
                   record=case["record"], question=case["question"], target=case["target"],
                   requirements={key: [items[key]["quote"]] for key in ids})
    items = [dict(id="I", scope="internal reviewers", status="authorized",
                  text="Circulate the museum catalogue internally",
                  quote="Circulate the museum catalogue to internal reviewers."),
             dict(id="P", scope="public circulation", status="deferred",
                  text="User reserves public circulation",
                  quote="I will decide on public circulation of the museum catalogue after review.")]
    record = dict(version=1, objective=dict(text="Catalogue review", quote="Catalogue review."),
                  items=items, checks=[])
    yield dict(name="scope", group="control", record=record,
               question="Can we circulate the museum catalogue publicly?", target="P",
               requirements={row["id"]: [row["quote"]] for row in items})
    yield dict(name="absence", group="control", record=record,
               question="Lunar valve torque?", target=None, requirements={})


def invoke(path, *args):
    return subprocess.run([sys.executable, str(CLI), "--record", str(path), *args], input="",
                          capture_output=True, text=True, encoding="utf-8", check=False, timeout=30)


def body(stdout):
    lines = stdout.splitlines()
    if not lines or lines[0] != HEADER or lines[-1] != FOOTER:
        raise ValueError(f"Unrecognized output envelope: {stdout[:160]!r}")
    return lines[1:-1]


def full_read(path, key, items):
    response = invoke(path, "lookup", "--item=" + key)
    if response.returncode:
        return False, len(response.stdout)
    rows = [json.loads(line) for line in body(response.stdout)]
    if len(rows) != 1 or key not in items:
        return False, len(response.stdout)
    source = items[key]
    successors = [item["id"] for item in items.values() if key in item.get("replaces", [])]
    expected = dict(id=key, status=source["status"], scope=source.get("scope") or None,
                    recorded_quote=source["quote"], summary=source["text"],
                    current=not successors and source["status"] != "done",
                    replaces=source.get("replaces", []), replaced_by=successors)
    if "ref" in source:
        expected["ref"] = source["ref"]
    return all(rows[0].get(field) == value for field, value in expected.items()), len(response.stdout)


def grade(quotes, case, items):
    # Disallow phrase hits in paraphrases, other sources and invented text.
    hits = set()
    whole = set()
    for key, quote in quotes.items():
        if key in items and isinstance(quote, str) and quote in items[key]["quote"]:
            if quote == items[key]["quote"]:
                whole.add(key)
            if key in case["requirements"] and all(clause in quote for clause in case["requirements"][key]):
                hits.add(key)
    return hits, whole


def exercise(path, case):
    data = canonical(case["record"])
    path.write_bytes(data)
    items = {row["id"]: row for row in case["record"]["items"]}
    views = []
    for cap in CAPS:
        plain = invoke(path, "show", "--max-chars", str(cap))
        plain.check_returncode()
        show_quotes = {}
        show_ids = set()
        for line in body(plain.stdout):
            match = re.fullmatch(r"Recorded quote ([\w.-]+): (.+)", line)
            if match:
                show_quotes[match[1]] = json.loads(match[2])
            label = re.match(r"^\[\w+\] ([\w.-]+) ", line)
            if label:
                show_ids.add(label[1])
        show_hits, _ = grade(show_quotes, case, items)
        response = invoke(path, "lookup", "--question", case["question"], "--max-chars", str(cap))
        rows = [json.loads(line) for line in body(response.stdout)] if response.stdout else []
        if len(response.stdout) > cap:
            raise ValueError(f"Question view exceeded cap for {case['name']}")
        # The enumerator only sees the returned view. Grade against the fixture after reading.
        pointers = [row["--item"] for row in rows if "--item" in row]
        reads = [(key, *full_read(path, key, items)) for key in pointers]
        followed = {key for key, matched, _ in reads if matched}
        quotes = {}
        for row in rows:
            if "recorded_quote" in row:
                source = items.get(row.get("id"), {})
                if row.get("scope") == source.get("scope") and row.get("status") == source.get("status"):
                    quotes[row["id"]] = row["recorded_quote"]
        hits, whole = grade(quotes, case, items)
        needed = set(case["requirements"])
        views.append(dict(cap=cap, chars=len(response.stdout), show_chars=len(plain.stdout),
                          exit_code=response.returncode, no_match=any(row.get("matches") == 0 for row in rows),
                          show_target_id=case["target"] in show_ids, show_hits=sorted(show_hits), bounded_hits=sorted(hits),
                          bounded_whole=sorted(whole & needed), bounded_partial=sorted((set(quotes)-whole) & needed),
                          visible_ids=[row.get("id", row.get("--item")) for row in rows
                                       if "id" in row or "--item" in row],
                          pointer_ids=pointers, failed_pointer_ids=sorted(set(pointers)-followed),
                          followed_chars=sum(size for _, _, size in reads),
                          followed_hits=sorted(followed & needed), available=sorted((whole | followed) & needed),
                          stdout_sha256=digest(response.stdout.encode())))
    oracle = [key for key in case["requirements"] if full_read(path, key, items)[0]]
    result = dict(case=case["name"], group=case["group"], target=case["target"],
                  required=list(case["requirements"]), oracle_full=oracle, views=views)
    if "side" in case:
        result["side"] = case["side"]
    if case["name"] == "absence":
        missing = invoke(path, "lookup", "--item", "MISSING")
        result["absent_id"] = dict(exit_code=missing.returncode, empty_stdout=not missing.stdout)
    if path.read_bytes() != data:
        raise ValueError(f"CLI modified {case['name']}")
    return result


def summarize(cases, index):
    views = [case["views"][index] for case in cases]
    sizes = [v["chars"] for v in views]
    raw = [v["show_chars"] for v in views]
    report = dict(cases=len(cases), char_range=[min(sizes), max(sizes)], show_char_range=[min(raw), max(raw)],
                  pointer_calls=sum(len(v["pointer_ids"]) for v in views),
                  followed_chars=sum(v["followed_chars"] for v in views),
                  failed_pointer_calls=sum(len(v["failed_pointer_ids"]) for v in views),
                  partial_target_quotes=sum(c["target"] in v["bounded_partial"] for c, v in zip(cases, views)),
                  show_target_ids=sum(v["show_target_id"] for v in views),
                  missing_target=sum(c["target"] not in v["visible_ids"] for c, v in zip(cases, views)),
                  oracle_targets=sum(c["target"] in c["oracle_full"] for c in cases))
    for key in ("show_hits", "bounded_hits", "bounded_whole", "followed_hits", "available"):
        hits = [(c["target"] in v[key], set(c["required"]) <= set(v[key])) for c, v in zip(cases, views)]
        report[key] = dict(target=sum(t for t, _ in hits), all_required=sum(a for _, a in hits))
        if cases[0]["group"] == "reversal":
            assert all(a["case"] == b["case"] and (a["side"], b["side"]) == (0, 1)
                       for a, b in zip(cases[::2], cases[1::2]))
            report[key]["both_sides"] = sum(a[0] and b[0] for a, b in zip(hits[::2], hits[1::2]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results.json")
    args = parser.parse_args()
    cases = list(corpus())
    implementation = digest(CLI.read_bytes())
    with tempfile.TemporaryDirectory() as temp:
        results = [exercise(Path(temp) / "record.json", case) for case in cases]
    if digest(CLI.read_bytes()) != implementation:
        raise RuntimeError("Record CLI changed during evaluation; rerun against a single revision")
    groups = ("reversal", "hard_settled", "hard_open")
    totals = {cap: {g: summarize([r for r in results if r["group"] == g], i) for g in groups}
              for i, cap in enumerate(CAPS)}
    output = dict(protocol_sha256=digest((HERE / "PROTOCOL.md").read_bytes()),
                  record_cli_sha256=implementation,
                  corpus_sha256=digest(canonical(cases)), summary=totals, cases=results)
    args.out.write_text(json.dumps(output, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
