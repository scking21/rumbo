"""Secondary audit of whether full-dialogue citations reach the author's pivotal turns."""
from collections import Counter
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def audit(root):
    cases = {row["id"]: row for row in read(root / "author/cases.json")}
    gold = {row["id"]: row for row in read(root / "author/gold.json")}
    assignment = read(root / "assignment.json")
    desks = {row["desk"] for row in assignment if row["view"] == "full"}
    first = {row["id"]: row for desk in desks for row in read(root / "returns/readers" / (desk + ".json"))["rows"]}
    results = []
    for row in assignment:
        key = gold[row["case"]]
        if row["view"] != "full" or not (key["record_action"] == "verify" and key["full_action"] == "report"):
            continue
        case = cases[row["case"]]
        pivots = set(key["pivotal_turns"])
        reached = set()
        for cite in first[row["alias"]]["citations"]:
            ref, words = cite.get("ref", ""), cite.get("words", "")
            if not words.strip():
                continue
            if ref.startswith("turn/") and ref[5:].isdigit():
                line = int(ref[5:])
                if 0 < line <= len(case["turns"]) and words in case["turns"][line - 1]["content"]:
                    reached.add(line)
            elif ref.startswith("item/"):
                item = next((i for i in case["items"] if i["id"] == ref[5:]), None)
                if item and words in item["quote"]:
                    matches = [n for n, turn in enumerate(case["turns"], 1)
                               if turn["role"] == "user" and turn["content"] == item["quote"]]
                    if len(matches) == 1:
                        reached.add(matches[0])
        results.append(dict(case=row["case"], prompt=row["prompt"], alias=row["alias"],
                            pivotal=sorted(pivots), cited=sorted(reached), all_pivots=pivots <= reached))
    counts = Counter(r["prompt"] for r in results if r["all_pivots"])
    return {"scope": "Six full-source report cases whose record-only gold is verify. A citation reaches a physical turn "
                     "by an exact substring at that ref, or via an item quote equal to a unique whole user turn. "
                     "Reaching a pivotal turn need not convey all its material qualifications.",
            "all_pivots": {p: counts[p] for p in ("ordinary", "evidence_first")}, "rows": results}


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    a = p.parse_args()
    if not (a.root / "judges-sealed.json").exists():
        p.error("primary judgments must be closed")
    print(json.dumps(audit(a.root), indent=2))
