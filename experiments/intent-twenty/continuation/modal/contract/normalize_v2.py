"""Post-hoc v2 receipt normalizer. Input ownership comes from the frozen desk roster."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path


class Pairs(list):
    """Distinguish a decoded JSON object from a JSON array before resolving keys."""


def validate_roster(roster):
    slots=set()
    cases=set()
    for rid,item in roster.items():
        slot=(item["desk"],item["position"])
        target=(item["case"],item["arm"])
        if not isinstance(rid,str) or slot in slots or target in cases:
            raise ValueError("Ambiguous assignment in the roster")
        slots.add(slot)
        cases.add(target)


def read_roster(path):
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):
            raise ValueError("Duplicate key in frozen assignment")
        return result
    roster=json.loads(path.read_bytes(),object_pairs_hook=unique)
    validate_roster(roster)
    return roster


def reject_constant(value):
    raise ValueError("Nonstandard JSON number")


def normalize(raw, expected):
    records=defaultdict(list)
    issues=[]
    for n,line in enumerate((raw or b"").splitlines(),1):
        if not line.strip():
            continue
        try:
            obj=json.loads(line,object_pairs_hook=Pairs,parse_constant=reject_constant)
        except (ValueError,UnicodeError,RecursionError):
            issues.append({"line":n,"issue":"malformed_json_unassigned"})
            continue
        if not isinstance(obj,Pairs):
            issues.append({"line":n,"issue":"non_object_unassigned"})
            continue
        ids=[v for k,v in obj if k=="id"]
        if not ids or any(not isinstance(v,str) for v in ids) or len(set(ids))!=1:
            issues.append({"line":n,"issue":"ambiguous_or_missing_id"})
            continue
        rid=ids[0]
        if rid not in expected:
            issues.append({"line":n,"issue":"unknown_or_wrong_desk_id"})
            continue
        row=dict(obj)
        turns=row.get("turns")
        valid=(len(obj)==len(row) and set(row)=={"id","verdict","turns"}
               and row["verdict"] in ("OK","ERROR") and type(turns) is list
               and len(turns)<=3 and all(type(t) is int and 1<=t<=expected[rid]["n_turns"] for t in turns))
        records[rid].append(row if valid else None)
        if not valid:
            issues.append({"line":n,"id":rid,"issue":"malformed_assigned_record"})
    result=[]
    for rid in sorted(expected):
        rows=records[rid]
        if len(rows)!=1:
            issues.append({"id":rid,"issue":"duplicate_id" if rows else "missing_id"})
        if len(rows)==1 and rows[0] is not None:
            result.append(rows[0])
        else:
            result.append({"id":rid,"verdict":None,"turns":[]})
    if raw is None:
        issues.append({"issue":"missing_desk_receipt"})
    return result,issues


def normalize_directory(roster,source,destination):
    validate_roster(roster)
    destination.mkdir(parents=True,exist_ok=False)
    audits={}
    derived={}
    for desk in sorted({v["desk"] for v in roster.values()}):
        path=source/(desk+".jsonl")
        raw=path.read_bytes() if path.is_file() else None
        expected={rid:v for rid,v in roster.items() if v["desk"]==desk}
        rows,issues=normalize(raw,expected)
        data="".join(json.dumps(r)+"\n" for r in rows).encode()
        (destination/path.name).write_bytes(data)
        derived[desk]=hashlib.sha256(data).hexdigest()
        audits[desk]={"raw_sha256":hashlib.sha256(raw).hexdigest() if raw is not None else None,
                      "normalized_sha256":derived[desk],"expected":len(expected),"issues":issues}
    return derived,audits
