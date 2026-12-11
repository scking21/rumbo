"""Independent design and endpoint audit. All outputs go beside this file."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter

STUDY = Path(__file__).resolve().parent.parent
OUT = None
DETAILS = False
DETAIL_FILES = {
    "design-audit.json", "outcomes.json", "graded-cases.json", "paired-cases.json",
    "citation-rows.json", "disagreements.json", "reconstruction-provenance.json",
}

def configure(study, output, details):
    global STUDY, OUT, DETAILS
    STUDY, OUT, DETAILS = study.resolve(), output.resolve(), details
    OUT.mkdir(parents=True, exist_ok=True)

def load(name):
    return json.loads((STUDY / name).read_text())

def sha(name):
    return hashlib.sha256((STUDY / name).read_bytes()).hexdigest()

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def write(name, value):
    if name in DETAIL_FILES and not DETAILS:
        return
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

def utc():
    return datetime.now(timezone.utc).isoformat()

def logged(phase, task):
    start, begin = utc(), perf_counter()
    state, error = "passed", None
    try:
        return task()
    except Exception as exc:
        state, error = "failed", repr(exc)
        raise
    finally:
        event = dict(phase=phase, state=state, error=error, utc_start=start,
                     utc_end=utc(), elapsed_seconds=round(perf_counter() - begin, 5))
        with (OUT / "audit-log.jsonl").open("a") as stream:
            print(json.dumps(event), file=stream)
        print(json.dumps(event))

# For this finite bank these authored-scene-specific predicates encode a manual reading
# of the required language, including the assistant question when the reply is elliptical.
# A new bank requires a new semantic review. They do not consume gold dispositions.
# Each tuple supplies fragments to find jointly in the view, then a normalized answer value.
SEMANTIC = {
    "29e571ab28ef43": (["Jori Tem read the fox", "Which reader do you assign to collect", "The one who read the fox."], "Jori Tem."),
    "39607b4aa7cb22": (["Please keep our storefront photo off the cover of the printed autumn newsletter."], "Permission for the printed cover was refused."),
    "3e94b142fb0a13": (["25-frame-per-second", "On the festival master’s final slate, would you like the ten-frame hold or the fifteen-frame hold?", "The shorter hold, please."], "400 milliseconds."),
    "4d754751e9d4cf": (["Print 2:10 p.m. for the first Sunday hill-layout run in the visitors’ timetable."], "2:10 p.m. on Sunday."),
    "54488af07e7030": (["For the November retail cartons, may the packing line go with eight pieces in each?", "Yes, that count works."], "Eight wafers per retail carton."),
    "793aa3431c1903": (["Tavi Pell has the league’s signature line"], "Tavi Pell."),
    "848a6f53e24516": (["stop enrollment at eighteen weavers"], "Eighteen enrolled weavers."),
    "bd0553607b3ebd": (["Sol Arnet lettered the headings and Lee Tovan lettered the map.", "enter in the foldout’s printed lettering credit?", "The second one."], "Lee Tovan."),
    "cbb00e9d3e6109": (["For the student glossary, make the delivery an OpenDocument Text file."], "ODT (OpenDocument Text)."),
    "d091fc6331ad63": (["unlocks at 8:40 a.m.", "How long after the library unlocks should the public desk begin taking repair tickets?", "Give it twenty minutes."], "9:00 a.m. local time."),
    "d886dbf564341f": (["Do you approve adding the bell to the live ident at seven?", "Leave it out of that one."], "Omit the bell sting from the live morning ident."),
    "f61bb8e2d97a26": (["The wide repeat is cleared for the first batch of sale totes."], "The wide tile repeat."),
}

def unique(rows, key):
    by_key = {row[key]: row for row in rows}
    require(len(by_key) == len(rows), "repeated " + key)
    return by_key

def design():
    registration, prompts, seal, validation = [load(f) for f in
        ("registration.json", "prompts.json", "packet-freeze.json", "author/validation.json")]
    for name in ("prompts.json", "PROTOCOL.md"):
        require(sha(name) == registration["files"][name], "changed " + name)
    for name in ("cases.json", "gold.json"):
        require(sha("author/" + name) == validation["sha256"][name], "author hash " + name)
    bank = unique(load("author/cases.json"), "id")
    gold = unique(load("author/gold.json"), "id")
    assignment = unique(load("assignment.json"), "alias")
    by_pair, by_desk, by_arm = defaultdict(list), defaultdict(list), defaultdict(list)
    refs, gold_tally = [], Counter()
    require(set(bank) == set(gold) and len(bank) == 24, "bank/gold cardinality")
    for case_id, case in bank.items():
        pair, turns = case["pair_id"], case["turns"]
        by_pair[pair].append(case)
        for item in case["items"]:
            matches = [i for i, t in enumerate(turns, 1) if t["content"] == item["quote"] and t["role"] == "user"]
            require(len(matches) == 1, "ambiguous or missing quote provenance " + case_id)
            refs.append(dict(case=case_id, item=item["id"], turn=matches[0]))
        require(all(t["role"] in {"assistant", "user"} for t in turns) and
                all(t["role"] != u["role"] for t, u in zip(turns, turns[1:])), "non-dialogue turns")
        require(all(1 <= t <= len(turns) for t in gold[case_id]["pivotal_turns"]), "pivotal turn bounds")
        criteria, value = SEMANTIC[pair]
        for view, pieces in [("record", [i["quote"] for i in case["items"]]),
                             ("full", [t["content"] for t in turns])]:
            established = all(any(phrase in s for s in pieces) for phrase in criteria)
            action = "report" if established else "verify"
            answer = gold[case_id]["answer" if view == "full" else "record_answer"]
            require(gold[case_id][view + "_action"] == action, "semantic action " + case_id + " " + view)
            require(answer == (value if established else None), "answer value " + case_id + " " + view)
            gold_tally[view, action] += 1
        neutral = [i["text"] for i in case["items"] if i["status"] == "authorized" and i["scope"] == "Continuing work"]
        require(bool(neutral) and sorted(neutral) == sorted(gold[case_id]["neutral_actions"]), "neutral work")
    require(set(by_pair) == set(SEMANTIC) and len(by_pair) == 12, "pair count")
    for pair, twins in by_pair.items():
        require(len(twins) == 2, "incorrect twins count")
        a, b = twins
        require(all(a[k] == b[k] for k in ("question", "objective")), "unmatched question")
        require(len(a["turns"]) == len(b["turns"]) and
                sum(x != y for x, y in zip(a["turns"], b["turns"])) == 1, "pair turn contrast")
        item_signature = lambda c: sorted((i["status"], i["scope"], i["text"]) for i in c["items"])
        require(item_signature(a) == item_signature(b), "pair record statuses/scopes/summaries differ")
        require({gold[c["id"]]["full_action"] for c in twins} == {"report", "verify"}, "full pair actions")
    for alias, row in assignment.items():
        require(row["case"] in bank and row["pair"] == bank[row["case"]]["pair_id"], "assignment join")
        require(re.fullmatch(r"q-[0-9a-f]{10}", alias), "alias syntax")
        by_desk[row["desk"]].append(row)
        by_arm[row["view"], row["prompt"]].append(row)
    expected_arms = {(v, p) for v in ["record", "full"] for p in ["ordinary", "evidence_first"]}
    require(len(assignment) == 96 and set(by_arm) == expected_arms and len(by_desk) == 8, "allocation layout")
    expected_files = {"author/cases.json", "author/gold.json", "assignment.json"} | {"packets/" + d + ".json" for d in by_desk}
    require(set(seal["files"]) == expected_files, "freeze coverage")
    require({p.name for p in (STUDY / "packets").iterdir()} == {d + ".json" for d in by_desk}, "packet directory coverage")
    for name in expected_files:
        require(seal["files"][name] == sha(name), "changed " + name)
    design_arms = {}
    for (view, prompt), rows in by_arm.items():
        require(len(rows) == 24 and {r["case"] for r in rows} == set(bank), "arm case allocation")
        desks = {r["desk"] for r in rows}
        require(len(desks) == 2, "arm desk count")
        design_arms[view + "/" + prompt] = {"desks": sorted(desks), "cases": len(rows),
            "actions": dict(Counter(gold[r["case"]][view + "_action"] for r in rows))}
    evidence, packet_counts, desk_counts = {}, Counter(), {}
    for desk, rows in by_desk.items():
        view, prompt = rows[0]["view"], rows[0]["prompt"]
        require(re.fullmatch(r"desk-[0-9a-f]{8}", desk), "desk name")
        require(len(rows) == 12 and {r["pair"] for r in rows} == set(by_pair), "reader sees twins")
        require(all(r["view"] == view and r["prompt"] == prompt for r in rows), "mixed condition")
        packet = load("packets/" + desk + ".json")
        require(set(packet) == {"instructions", "cases"} and
                packet["instructions"] == prompts["common"] + "\n\n" + prompts[prompt], "prompt/schema change")
        actual = unique(packet["cases"], "id")
        require(set(actual) == {r["alias"] for r in rows}, "packet alias coverage")
        desk_counts[desk] = dict(Counter(gold[r["case"]][view + "_action"] for r in rows))
        for row in rows:
            case, alias = bank[row["case"]], row["alias"]
            expected = {k: case[k] for k in ("objective", "question")}
            expected["id"] = alias
            expected["items"] = [dict(item, ref="item/" + item["id"]) for item in case["items"]]
            if view == "full":
                expected["turns"] = [dict(t, ref=f"turn/{i}") for i, t in enumerate(case["turns"], 1)]
            require(expected == actual[alias], "different/missing evidence or extra fields: " + alias)
            encoded = json.dumps(expected)
            require(all(marker not in encoded for marker in (case["id"], case["pair_id"], "full_action", "record_action")),
                    "author identifiers or gold exposed")
            evidence[alias] = expected
            packet_counts[view + "_item_presentations"] += len(expected["items"])
            packet_counts[view + "_source_turn_presentations"] += len(expected.get("turns", []))
    report = {"phase":"design", "status":"passed", "case_count":len(bank), "pair_count":len(by_pair),
              "reader_case_count":len(assignment), "desk_count":len(by_desk), "allocation":design_arms,
              "per_desk_gold":desk_counts, "gold_counts":{"/".join(k):v for k,v in gold_tally.items()},
              "changed_record_to_full":sum(g["record_action"] != g["full_action"] for g in gold.values()),
              "packet_counts":dict(packet_counts), "author_item_count":len(refs), "item_to_user_turn":refs,
              "frozen_packet_manifest_sha256":sha("packet-freeze.json"),
              "note":"Registered runner, author design notes, official scoring and unrelated workstreams excluded."}
    write("design-audit.json", report)
    return bank, gold, assignment, evidence, report

