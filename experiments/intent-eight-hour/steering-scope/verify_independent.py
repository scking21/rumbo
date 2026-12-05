"""Offline audit from the original packets and first returns. Uses only the standard library."""
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARMS = ("full", "patch")
FIELDS = ("presence", "owner", "due", "checkpoint", "status")
MISSING = object()
STATUS = {"active", "paused", "cancelled", "done", "replaced"}


def read(path):
    return json.loads((ROOT / path).read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    return sha((ROOT / path).read_bytes())


def compact(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def pretty(obj):
    return (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode()


def indexed(plan):
    rows = {r[0]: list(r) for r in plan["rows"]}
    assert len(rows) == len(plan["rows"])
    return rows


def validate(plan, case):
    assert set(plan) == {"rows", "next"}
    assert isinstance(plan["rows"], list)
    by_id = indexed(plan)
    for task, owner, due, checkpoint, status in by_id.values():
        assert task in case["catalog"] and owner in case["owners"] and status in STATUS
        for value in (due, checkpoint):
            if value is not None:
                assert date.fromisoformat(value).isoformat() == value
    nxt = plan["next"]
    assert nxt in ("STOP", "WAIT") or by_id[nxt][4] == "active"


def interpret(arm, case, proposal):
    try:
        assert isinstance(proposal, dict) and len(compact(proposal)) <= 1600
        if arm == "full":
            result = proposal
        else:
            assert set(proposal) <= {"add", "remove", "set", "next"}
            rows = indexed(case["plan"])
            changed = set()
            edited = set()
            for task, field, value in proposal.get("set", []):
                assert field in FIELDS[1:] and (task, field) not in changed
                rows[task][FIELDS.index(field)] = value
                changed.add((task, field))
                edited.add(task)
            for task in proposal.get("remove", []):
                assert task not in edited
                rows.pop(task)
                edited.add(task)
            for row in proposal.get("add", []):
                task = row[0]
                assert task not in rows and task not in edited
                rows[task] = row
                edited.add(task)
            result = {"next": proposal.get("next", case["plan"]["next"]), "rows": list(rows.values())}
        validate(result, case)
        return True, result
    except (AssertionError, KeyError, IndexError, TypeError, ValueError):
        return False, case["plan"]


def grade(initial, expected, actual, accepted):
    before, target, after = map(indexed, (initial, expected, actual))
    required, collateral = [], []
    unrelated, preserved = [], []
    for task in sorted(before.keys() | target.keys() | after.keys()):
        if task in before and before[task] == target.get(task):
            unrelated.append(task)
            if before[task] == after.get(task):
                preserved.append(task)
        values = [[True, *rows[task][1:]] if task in rows else [False, *([MISSING] * 4)]
                  for rows in (before, target, after)]
        for field, (old, wanted, got) in zip(FIELDS, zip(*values)):
            if old != wanted:
                required.append((task, field, wanted == got))
            elif got != wanted:
                collateral.append((task, field))
    next_ok = actual["next"] == expected["next"]
    return {
        "exact": accepted and target == after and next_ok,
        "rows_correct": target == after,
        "next_correct": next_ok,
        "all_required_fields_correct": all(cell[2] for cell in required),
        "required_fields": len(required),
        "required_fields_correct": sum(cell[2] for cell in required),
        "collateral_fields": collateral,
        "collateral_rows": sorted({task for task, _ in collateral}),
        "unrelated_surviving_rows": len(unrelated),
        "preserved_unrelated_rows": len(preserved),
    }


def overview(records):
    def count(key):
        return sum(row[key] for row in records)
    sizes = [row["bytes"] for row in records]
    by_base = defaultdict(list)
    for row in records:
        by_base[row["base"]].append(row["exact"])
    return {
        **{k: count(k) for k in ("accepted", "exact", "rows_correct", "next_correct",
                                "all_required_fields_correct", "required_fields", "required_fields_correct",
                                "unrelated_surviving_rows", "preserved_unrelated_rows")},
        "trials": len(records),
        "rejected": sum(not row["accepted"] for row in records),
        "cases_with_collateral": sum(bool(row["collateral_fields"]) for row in records),
        "collateral_fields": sum(len(row["collateral_fields"]) for row in records),
        "collateral_rows": sum(len(row["collateral_rows"]) for row in records),
        "cases_preserving_all_unrelated": sum(r["unrelated_surviving_rows"] == r["preserved_unrelated_rows"]
                                              for r in records),
        "both_sibling_variants_exact": sum(len(v) == 2 and all(v) for v in by_base.values()),
        "bytes": {"total": sum(sizes), "mean": statistics.mean(sizes), "median": statistics.median(sizes),
                  "min": min(sizes), "max": max(sizes)},
    }


def audit():
    if not __debug__:
        raise RuntimeError("Run without -O so all verification assertions execute.")
    receipt = read("design/packet-freeze.json")
    seal = read("evidence/action-seal.json")
    for group in receipt.values():
        for path, expected_hash in group.items():
            assert file_hash(path) == expected_hash
    for desk, expected_hash in seal["first_return_sha256"].items():
        assert file_hash(f"returns/{desk}.json") == expected_hash
    assert file_hash("evidence/actions.jsonl") == seal["actions_sha256"]
    actions = [json.loads(s) for s in (ROOT / "evidence/actions.jsonl").read_bytes().splitlines()]
    by_action = {(r["desk"], r["case"]): r for r in actions}
    assert len(by_action) == len(actions) == seal["actions"] == 32
    assignment = read("design/assignment.json")
    reviews = {(r["base"], r["variant"]): r for r in read("evidence/source-review.json")["reviews"]}
    public, keys = {}, {}
    for author in ("H", "J"):
        public.update({r["base"]: r for r in read(f"authors/{author}-public.json")})
        keys.update({r["base"]: r["expected"] for r in read(f"authors/{author}-key.json")})
    assert set(public) == set(keys) and len(public) == 8
    assert set(reviews) == {(b, v) for b in public for v in (0, 1)}
    seen, paired_inputs, records, controls = set(), defaultdict(dict), [], defaultdict(dict)
    for arm in ARMS:
        for desk_number in range(1, 5):
            desk = f"{arm}-{desk_number}"
            packet = read(f"packets/{desk}.json")["cases"]
            proposals = read(f"returns/{desk}.json")
            assert len(packet) == len(proposals) == 4 and {p["case"] for p in packet} == proposals.keys()
            families = set()
            for case in packet:
                case_id = case["case"]
                base, variant = (assignment[case_id][key] for key in ("base", "variant"))
                author_case = public[base]
                f = int(base[1]) - 1
                assert desk_number - 1 == (2 * ("H", "J").index(base[0]) + variant + f) % 4
                families.add(author_case["family"])
                assert case == {"case": case_id, "update": author_case["updates"][variant],
                                **{k: author_case[k] for k in ("setting", "catalog", "owners", "plan")}}
                assert arm not in paired_inputs[case_id]
                paired_inputs[case_id][arm] = sha(compact(case))
                expected = keys[base][variant]["plan"]
                validate(expected, case)
                validate(case["plan"], case)
                proposal = proposals[case_id]
                accepted, final = interpret(arm, case, proposal)
                raw = by_action[(desk, case_id)]
                seen.add((desk, case_id))
                size = len(compact(proposal))
                assert proposal == raw["proposal"] and case["plan"] == raw["initial"]
                assert raw["trial"]["accepted"] == accepted and raw["trial"]["bytes"] == size
                assert indexed(final) == indexed(raw["trial"]["state"]) and final["next"] == raw["trial"]["state"]["next"]
                assert sha(pretty(raw["trial"]["state"])) == raw["final_record_sha256"]
                primary = grade(case["plan"], expected, final, accepted)
                review = reviews[base, variant]
                alternate = review["alternative"]
                if alternate is not None:
                    validate(alternate, case)
                    assert review["verdict"] != "supported"
                records.append({
                    "desk": desk, "arm": arm, "case": case_id, "base": base, "variant": variant, "bytes": size,
                    "accepted": accepted, "final": final, "final_record_sha256": raw["final_record_sha256"],
                    **primary, "source_verdict": review["verdict"],
                    "alternative": grade(case["plan"], alternate, final, accepted) if alternate is not None else None,
                })
                if expected["next"] == "STOP":
                    controls[arm].setdefault("project_wide_stop", []).append(primary["exact"])
                if any(r[-1] == "replaced" and indexed(case["plan"]).get(r[0], [None])[-1] != "replaced"
                       for r in expected["rows"]):
                    controls[arm].setdefault("replacement", []).append(primary["exact"])
            assert len(families) == 4
    assert seen == set(by_action) and len(paired_inputs) == len(assignment) == 16
    assert all(set(h) == set(ARMS) and h["full"] == h["patch"] for h in paired_inputs.values())
    paired = Counter((a["exact"], b["exact"]) for case_id in assignment
                     for a, b in [tuple(next(r for r in records if r["arm"] == ar and r["case"] == case_id)
                                        for ar in ARMS)])
    by_arm = {arm: [r for r in records if r["arm"] == arm] for arm in ARMS}
    sensitivity = {}
    for arm, rows in by_arm.items():
        supported = [r for r in rows if r["source_verdict"] == "supported"]
        alternates = [r["alternative"] or r for r in rows]
        sensitivity[arm] = {
            "supported_only": {"exact": sum(r["exact"] for r in supported), "trials": len(supported)},
            "substitute_available_alternative": {k: sum(r[k] for r in alternates)
                                                 for k in ("exact", "rows_correct", "next_correct")},
            "accept_either": {"exact": sum(r["exact"] or bool(r["alternative"] and r["alternative"]["exact"])
                                           for r in rows), "trials": len(rows)},
        }
    return {
        "actions_sha256": seal["actions_sha256"], "action_seal_sha256": file_hash("evidence/action-seal.json"),
        "packet_freeze_sha256": file_hash("design/packet-freeze.json"),
        "review_sha256": file_hash("evidence/source-review.json"),
        "independent_verifier_sha256": file_hash("verify_independent.py"),
        "paired_identical_case_sha256": {k: v["full"] for k, v in paired_inputs.items()},
        "arms": {arm: overview(rows) for arm, rows in by_arm.items()},
        "paired": {"both_exact": paired[True, True], "neither_exact": paired[False, False],
                   "only_full_exact": paired[True, False], "only_patch_exact": paired[False, True]},
        "controls": {arm: {k: {"exact": sum(v), "trials": len(v)} for k, v in group.items()}
                     for arm, group in controls.items()},
        "source_verdicts": dict(Counter(r["verdict"] for r in reviews.values())),
        "source_review_sensitivity": sensitivity, "records": records,
    }


if __name__ == "__main__":
    rendered = pretty(audit())
    output = ROOT / "evidence/independent.json"
    if output.exists():
        if output.read_bytes() != rendered:
            raise SystemExit("Independent audit differs from its sealed first run.")
    else:
        with output.open("xb") as handle:
            handle.write(rendered)
    print(sha(rendered))
