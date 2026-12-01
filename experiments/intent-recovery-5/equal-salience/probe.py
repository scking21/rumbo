#!/usr/bin/env python3
"""Check whether two budgeted views retain the right scoped tag after a swap."""
import argparse
import copy
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path


NOUNS = [
    ("torch","flashlight"), ("rucksack","backpack"), ("spanner","wrench"),
    ("brolly","umbrella"), ("pushchair","stroller"), ("draughtboard","checkerboard"),
    ("settee","sofa"), ("dungarees","overalls"), ("flannel","washcloth"),
    ("thermos","vacuum flask"), ("sieve","strainer"), ("cutlery","flatware"),
]
LOCATIONS = ("Marsden","Hexton","Wistow","Peldon")
STATUSES = ("commitment","authorized","preference","draft")
PATTERNS = (
    "Tag for the {noun} at {area}: {tag}.",
    "The {area} entry for the {noun} bears tag {tag}.",
    "Inventory tag {tag} belongs with the {noun} in {area}.",
    "In {area}, the tag listed for the {noun} is {tag}.",
)
LIMIT = 1500
ARMS = ("baseline","query","coverage","provenance","active")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def frozen(obj):
    return json.dumps(obj, separators=(",",":"), sort_keys=True, ensure_ascii=False).encode("utf-8")


def fixture(ni, li, quartile):
    key = f"equaltag-v1|{ni}|{li}|{quartile}".encode("ascii")
    seed = digest(key)
    rng = random.Random(int(seed,16))
    n = len(NOUNS) * len(LOCATIONS)
    ids = [f"R{x:05d}" for x in rng.sample(range(100000),n)]
    tags = [f"K{x:05d}" for x in rng.sample(range(100000),n)]
    target = ni * 4 + li
    rival = ni * 4 + rng.choice([j for j in range(4) if j != li])
    order = [row for row in range(n) if row != target]
    rng.shuffle(order)
    position = quartile * (n//4) + rng.randrange(n//4)
    order.insert(position,target)
    answers = (tags[target],tags[rival])
    qs = tuple(f"Which tag appears in the {LOCATIONS[li]} entry for the {term}?" for term in NOUNS[ni])
    records = []
    for side in (0,1):
        items = []
        for row in order:
            subject,location = divmod(row,4)
            tag = tags[row]
            if side:
                if row == target:
                    tag = tags[rival]
                elif row == rival:
                    tag = tags[target]
            pattern = (subject + 2*location + quartile) % 4
            text = PATTERNS[pattern].format(noun=NOUNS[subject][0],area=LOCATIONS[location],tag=tag)
            items.append(dict(id=ids[row],status=STATUSES[(subject+location+quartile)%4],
                              scope=LOCATIONS[location],text=text,quote=text))
        records.append(dict(version=1, objective=dict(text="Maintain the inventory.",quote="Maintain the inventory."),
                            items=items, checks=[]))
    return dict(seed=seed,subject=NOUNS[ni][0],alias=NOUNS[ni][1],scope=LOCATIONS[li],
                position=position,quartile=quartile+1,target_id=ids[target],rival_id=ids[rival],
                rival_scope=LOCATIONS[rival%4],status=STATUSES[(ni+li+quartile)%4],pattern=(ni+2*li+quartile)%4,
                answers=answers,questions=qs,records=records)


def expect(condition, message):
    if not condition:
        raise ValueError(message)


def check_fixture(f):
    a,b=f["records"]
    ai,bi=a["items"],b["items"]
    tags=lambda rows: sorted(re.search(r"\bK\d{5}\b",row["quote"])[0] for row in rows)
    expect(len(ai)==len(bi)==48 and len(set(tags(ai)))==48 and tags(ai)==tags(bi), "unbalanced tags")
    expect(all(x["id"]==y["id"] and x["status"]==y["status"] and x["scope"]==y["scope"] for x,y in zip(ai,bi)),
           "changed non-tag attributes")
    expect({x["id"] for x,y in zip(ai,bi) if x!=y}=={f["target_id"],f["rival_id"]},"swap mismatch")
    expect(Counter(x["status"] for x in ai)=={s:12 for s in STATUSES},"unbalanced status")
    expect(len({x["id"] for x in ai})==48,"duplicate ID")
    expect(f["answers"][0] in ai[f["position"]]["quote"] and f["answers"][1] in bi[f["position"]]["quote"],
           "wrong target position")


def contains(line, word):
    return re.search(r"(?<!\w)"+re.escape(word)+r"(?!\w)", line, re.IGNORECASE) is not None


def evidence(view, subject, location, own, rival):
    bound = any(contains(line,own) and contains(line,subject) and contains(line,location) for line in view.splitlines())
    return bound, not contains(view,rival)


def score(exp, f, arm, question):
    bound=[]
    excluded=[]
    hashes=[]
    scoped_quotes=[]
    for side, original in enumerate(f["records"]):
        record=copy.deepcopy(original)
        view=exp.render(arm,record,question,None,LIMIT)
        expect(isinstance(view,str) and len(view)<=LIMIT, "render size contract")
        expect(record==original, "renderer modified its input")
        own,other=f["answers"][side],f["answers"][1-side]
        grounded,no_rival=evidence(view,f["subject"],f["scope"],own,other)
        bound.append(grounded)
        excluded.append(no_rival)
        hashes.append(digest(view.encode("utf-8")))
        # Post-hoc explanation of how many current-location entries share the budget.
        scoped_quotes.append(sum(row["quote"] in view for row in original["items"] if row["scope"]==f["scope"]))
    return dict(pair=all(bound), pair_excludes_rival=all(bound) and all(excluded), side_hits=sum(bound),
                sides_with_evidence_excluding_rival=sum(b and e for b,e in zip(bound,excluded)),
                identical=hashes[0]==hashes[1],view_sha256=hashes,
                scoped_full_quotes=scoped_quotes)


def summarize(events):
    report={}
    for arm in ARMS:
        scores=[e["arms"][arm] for e in events]
        arms={}
        for condition in ("named","synonym"):
            arms[condition]={k:sum(v[condition][k] for v in scores) for k in (
                "pair","pair_excludes_rival","side_hits","sides_with_evidence_excluding_rival","identical")}
        arms["location_quote_histogram"]={c:dict(sorted(Counter(n for v in scores for n in v[c]["scoped_full_quotes"]).items()))
                                           for c in ("named","synonym")}
        arms["named_only"]=sum(v["named"]["pair"] and not v["synonym"]["pair"] for v in scores)
        arms["synonym_only"]=sum(v["synonym"]["pair"] and not v["named"]["pair"] for v in scores)
        report[arm]=arms
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment",type=Path,default=Path(__file__).resolve().parents[1],
                        help="Path containing the checked-in experiment.py and candidates/")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    exp_path=args.experiment.resolve()
    sys.path.insert(0,str(exp_path))
    import experiment as exp
    expect(Path(exp.__file__).resolve()==exp_path/"experiment.py","incorrect experiment import")
    events=[]
    for i in range(len(NOUNS)):
        for j in range(len(LOCATIONS)):
            for q in range(4):
                f=fixture(i,j,q)
                check_fixture(f)
                event={k:v for k,v in f.items() if k not in ("records","answers","questions")}
                event["records_sha256"]=[digest(frozen(r)) for r in f["records"]]
                event["arms"]={arm:{c:score(exp,f,arm,quest) for c,quest in zip(("named","synonym"),f["questions"])}
                               for arm in ARMS}
                events.append(event)
    for key in ("quartile","status","pattern"):
        expect(sorted(Counter(e[key] for e in events).values())==[48]*4, f"unbalanced {key}")
    expect(len(events)==192, "incomplete catalogue")
    hashes={p.name:digest(p.read_bytes()) for p in (exp_path/"candidates").glob("*.py") if p.stem in ARMS}
    hashes["record.py"]=digest((exp.ROOT/"rumbo/scripts/record.py").read_bytes())
    hashes["experiment.py"]=digest((exp_path/"experiment.py").read_bytes())
    summary=dict(pairs=len(events), views=192*2*2*len(ARMS), limit=LIMIT, hashes=hashes,
                 totals=summarize(events), by_quartile={q:summarize([e for e in events if e["quartile"]==q])
                                                         for q in (1,2,3,4)})
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"results.json").write_text(json.dumps(summary,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    with (args.out/"events.jsonl").open("w",encoding="utf-8") as output:
        for e in events:
            output.write(frozen(e).decode("utf-8")+"\n")
    print(json.dumps(summary["totals"],indent=2))


if __name__=="__main__":
    main()
