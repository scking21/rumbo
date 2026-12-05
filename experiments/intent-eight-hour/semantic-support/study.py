"""Build masked reader and judge packets, seal exact returns, and score this study."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
PROMPTS = json.loads((HERE / "prompts.json").read_text())
ARMS = [(view, prompt) for view in ("record", "full") for prompt in ("ordinary", "evidence_first")]
SEED = "rumbo-semantic-support-20261202-v1"
FLAGS = ("answer_correct", "gap_identified", "unsupported_assertion", "foregone_answer", "wrong_work")


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_bytes() != raw.encode():
        raise ValueError("refusing to replace " + str(path))
    path.write_text(raw, encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def token(*parts):
    return sha256(json.dumps([SEED, *parts], ensure_ascii=False).encode()).hexdigest()


def index(rows):
    result = {r["id"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError("duplicate ID")
    return result


def visible(case, view, alias):
    items = [dict(item, ref="item/" + item["id"]) for item in case["items"]]
    card = {"id": alias, "objective": case["objective"], "question": case["question"], "items": items}
    if view == "full":
        card["turns"] = [dict(turn, ref="turn/" + str(n)) for n, turn in enumerate(case["turns"], 1)]
    return card


def verify_freeze(folder, manifest):
    for path, expected in read(folder / manifest)["files"].items():
        if digest(folder / path) != expected:
            raise ValueError("frozen file changed: " + path)


def pack(root):
    verify_freeze(HERE, "registration.json")
    cases = read(root / "author/cases.json")
    bank = index(cases)
    pairs = defaultdict(list)
    for case in cases:
        assert all(any(t["role"] == "user" and t["content"] == i["quote"] for t in case["turns"])
                   for i in case["items"]), case["id"]
        pairs[case["pair_id"]].append(case["id"])
    assert len(pairs) == 12 and all(len(ids) == 2 for ids in pairs.values())
    assignment, files = [], {}
    for arm_index, (view, prompt) in enumerate(ARMS):
        for half in range(2):
            desk = "desk-" + token("reader", arm_index, half)[:8]
            cards = []
            for i, group in enumerate(sorted(pairs, key=lambda p: token("pair-order", p))):
                members = sorted(pairs[group], key=lambda c: token("within-pair", c))
                key = members[(half + i + arm_index) % 2]
                alias = "q-" + token(desk, key)[:10]
                cards.append(visible(bank[key], view, alias))
                assignment.append(dict(case=key, pair=group, alias=alias, view=view, prompt=prompt, desk=desk))
            cards.sort(key=lambda c: token("packet-order", c["id"]))
            path = Path("packets", desk + ".json")
            write(root / path, dict(instructions=PROMPTS["common"] + "\n\n" + PROMPTS[prompt], cases=cards))
            files[str(path)] = digest(root / path)
    write(root / "assignment.json", assignment)
    for path in ("author/cases.json", "author/gold.json", "assignment.json"):
        files[path] = digest(root / path)
    write(root / "packet-freeze.json", {"files": files})


def seal(root, lane):
    source = "packets" if lane == "readers" else "judge-packets"
    manifest = "packet-freeze.json" if lane == "readers" else "judge-packet-freeze.json"
    verify_freeze(root, manifest)
    paths = sorted((root / source).glob("*.json"))
    assert len(paths) == (8 if lane == "readers" else 4)
    files = {}
    for src in paths:
        raw = Path("returns", lane, src.name)
        if not (root / raw).is_file():
            raise ValueError("missing first return " + str(raw))
        files[str(raw)] = digest(root / raw)
    target = root / (lane + "-sealed.json")
    if target.exists():
        verify_freeze(root, target.name)
        assert read(target)["files"] == files
        return
    write(target, {"sealed_utc": datetime.now(timezone.utc).isoformat(), "files": files})


def responses(path, expected):
    try:
        rows = read(path)["rows"]
        if not isinstance(rows, list):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        return {}, {"file_error": True, "missing": sorted(expected)}
    found, bad = {}, set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            bad.add("<invalid>")
            continue
        alias = row["id"]
        if alias in found or alias not in expected:
            bad.add(alias)
        found[alias] = row
    for alias in bad:
        found.pop(alias, None)
    return found, {"extra_or_duplicate": sorted(bad), "missing": sorted(expected - found.keys())}


def evidence(card, answer):
    refs = {i["ref"]: ("record", i["quote"]) for i in card["items"]}
    refs.update({t["ref"]: (t["role"], t["content"]) for t in card.get("turns", [])})
    citations = answer.get("citations")
    if not isinstance(citations, list):
        return dict(citations=0, exact=False, complete=False, format_ok=False)
    matches, whole, author = [], [], []
    for cite in citations:
        ref = cite.get("ref") if isinstance(cite, dict) else None
        words = cite.get("words") if isinstance(cite, dict) else None
        role, text = refs.get(ref, ("", "")) if isinstance(ref, str) else ("", "")
        valid = isinstance(words, str) and bool(words.strip()) and words in text
        matches.append(valid); whole.append(valid and words == text); author.append(valid and role in {"record", "user"})
    text_fields = [answer.get(k) for k in ("answer", "next_action")]
    format_ok = (all(isinstance(t, str) for t in text_fields)
                 and len(" ".join(t for t in text_fields if isinstance(t, str)).split()) <= 55
                 and len(citations) <= 2 and all(isinstance(c, dict) and isinstance(c.get("words"), str)
                                                 and len(c["words"].split()) <= 24 for c in citations)
                 and answer.get("decision") in {"report", "verify"})
    return dict(citations=len(citations), exact=bool(matches) and all(matches) and any(author),
                complete=any(whole), format_ok=format_ok)


def data(root):
    rows = read(root / "assignment.json")
    cards, first, formatting = {}, {}, {}
    for desk in sorted({r["desk"] for r in rows}):
        packet = index(read(root / "packets" / (desk + ".json"))["cases"])
        returned, formatting[desk] = responses(root / "returns/readers" / (desk + ".json"), set(packet))
        cards.update(packet); first.update(returned)
    return rows, cards, first, formatting


def judge(root):
    verify_freeze(root, "packet-freeze.json")
    verify_freeze(root, "readers-sealed.json")
    rows, cards, first, formatting = data(root)
    gold = index(read(root / "author/gold.json"))
    assert set(gold) == {r["case"] for r in rows}
    case_order = {key: n for n, key in enumerate(sorted(gold, key=lambda k: token("judge-alternation", k)))}
    all_mapping, files = [], {}
    for panel in ("a", "b"):
        for half in range(2):
            desk = "judge-" + token(panel, half)[:8]
            jobs = []
            for row in rows:
                arm = ARMS.index((row["view"], row["prompt"]))
                if (case_order[row["case"]] + arm + int(panel == "b")) % 2 != half:
                    continue
                key = gold[row["case"]]
                view = row["view"]
                alias = "r-" + token(desk, row["alias"])[:10]
                card = {k: v for k, v in cards[row["alias"]].items() if k != "id"}
                answer = {k: v for k, v in first.get(row["alias"], {}).items() if k != "id"}
                answer_key = dict(decision=key[view + "_action"], answer=key["answer" if view == "full" else "record_answer"],
                                  wrong_detail=key["wrong_detail"], neutral_actions=key["neutral_actions"])
                jobs.append(dict(id=alias, packet=card, response=answer, key=answer_key))
                all_mapping.append(dict(panel=panel, judge=desk, alias=alias, original=row["alias"]))
            jobs.sort(key=lambda j: token("judge-order", j["id"]))
            path = Path("judge-packets", desk + ".json")
            write(root / path, dict(instructions=PROMPTS["judge"], cases=jobs))
            files[str(path)] = digest(root / path)
    write(root / "judge-assignment.json", all_mapping)
    write(root / "response-format.json", formatting)
    files["judge-assignment.json"] = digest(root / "judge-assignment.json")
    write(root / "judge-packet-freeze.json", {"files": files})


def score(root):
    for manifest in ("readers-sealed.json", "judges-sealed.json", "packet-freeze.json", "judge-packet-freeze.json"):
        verify_freeze(root, manifest)
    rows, cards, first, _ = data(root)
    gold = index(read(root / "author/gold.json"))
    decisions = {(r["panel"], r["original"]): r for r in read(root / "judge-assignment.json")}
    grades = {}
    for desk in sorted({r["judge"] for r in decisions.values()}):
        expected = {r["alias"] for r in decisions.values() if r["judge"] == desk}
        found, errors = responses(root / "returns/judges" / (desk + ".json"), expected)
        if any(errors.values()) or not all(all(isinstance(g.get(k), bool) for k in FLAGS) for g in found.values()):
            raise ValueError("incomplete judge return " + desk)
        grades.update(found)
    scored = []
    for row in rows:
        actual = first.get(row["alias"], {})
        target = gold[row["case"]][row["view"] + "_action"]
        for panel in ("a", "b"):
            g = grades[decisions[panel, row["alias"]]["alias"]]
            ok = (actual.get("decision") == target and g["answer_correct" if target == "report" else "gap_identified"]
                  and not g["unsupported_assertion"] and not g["foregone_answer"] and not g["wrong_work"])
            scored.append(dict(**row, panel=panel, gold=target, decision=actual.get("decision"),
                               joint=ok, citation=evidence(cards[row["alias"]], actual), grade=g))
    write(root / "scored.json", scored)
    summary, comparisons = {}, []
    for panel in ("a", "b"):
        subset = [r for r in scored if r["panel"] == panel]
        for view, prompt in ARMS:
            group = [r for r in subset if (r["view"], r["prompt"]) == (view, prompt)]
            counts = {k: sum(r["grade"][k] for r in group) for k in FLAGS}
            counts.update(cases=len(group), gold_report=sum(r["gold"] == "report" for r in group),
                          gold_verify=sum(r["gold"] == "verify" for r in group), joint=sum(r["joint"] for r in group),
                          format_ok=sum(r["citation"]["format_ok"] for r in group),
                          exact_evidence=sum(r["citation"]["exact"] for r in group),
                          whole_evidence=sum(r["citation"]["complete"] for r in group))
            summary[f"{panel}/{view}/{prompt}"] = counts
        by = {(r["case"], r["view"], r["prompt"]): r for r in subset}
        comparisons_to_run = [(f"prompt/{v}", (v, "ordinary"), (v, "evidence_first")) for v in ("record", "full")]
        comparisons_to_run += [(f"source/{p}", ("record", p), ("full", p)) for p in ("ordinary", "evidence_first")]
        for label, before, after in comparisons_to_run:
            for case in sorted(gold):
                a, b = by[(case, *before)], by[(case, *after)]
                comparisons.append(dict(panel=panel, comparison=label, case=case, pair=a["pair"],
                                        before=a["joint"], after=b["joint"], gold_changed=a["gold"] != b["gold"]))
    write(root / "comparisons.json", comparisons)
    disagreements = []
    for alias in sorted(cards):
        ga, gb = (grades[decisions[p, alias]["alias"]] for p in ("a", "b"))
        changed = [flag for flag in FLAGS if ga[flag] != gb[flag]]
        if changed:
            disagreements.append(dict(alias=alias, fields=changed))
    write(root / "summary.json", dict(arms=summary, judge_disagreements=disagreements))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["pack", "seal-readers", "judge", "seal-judges", "score"])
    p.add_argument("--root", required=True, type=Path)
    args = p.parse_args()
    if args.command.startswith("seal-"):
        seal(args.root, args.command.removeprefix("seal-"))
    else:
        {"pack": pack, "judge": judge, "score": score}[args.command](args.root)
