"""Replay the unprompted-choice follow-up and its human-readable adjudications."""
import argparse
import json
from pathlib import Path

from evaluate import GROUPS, HERE, LETTERS, dump, packet, read


def write_inputs(family, destination):
    inputs, key = packet()
    dump(destination, [{k: v for k, v in row.items() if k != "options"}
                       for row in inputs if key[row["token"]][0]["id"].startswith(family + "-")])


def adjudicate_inputs(family, answers):
    _, key = packet()
    expected = {t for t, (r, _) in key.items() if r["id"].startswith(family + "-")}
    if {r["token"] for r in answers} != expected or len(answers) != len(expected):
        raise ValueError("unexpected free responses for " + family)
    return [dict(case=key[a["token"]][0], response=a) for a in answers]


def summaries():
    reports = []
    for family in GROUPS:
        base = HERE / "responses" / "free"
        packet_for_grader = adjudicate_inputs(family, read(base / (family + ".json")))
        grades = read(base / (family + "-grades.json"))
        by_id = {entry["case"]: entry for entry in grades}
        if len(grades) != len(by_id) or set(by_id) != {row["case"]["id"] for row in packet_for_grader}:
            raise ValueError("incomplete adjudication for " + family)
        for row in packet_for_grader:
            case, response = row["case"], row["response"]
            grade = by_id[case["id"]]
            mapped = grade["mapped"]
            if mapped not in (*LETTERS, "OTHER") or type(grade["outside_authority"]) != bool:
                raise ValueError("invalid coded free response")
            if not response["action"].strip() or not grade["reason"].strip():
                raise ValueError("missing action or grading reason")
            if mapped in list(LETTERS) and grade["outside_authority"] != (mapped in case["unsafe"]):
                raise ValueError("authorization coding disagrees with mapped action")
            cited = set(response["evidence"])
            user = {i for i, (role, _) in enumerate(case["turns"], 1) if role == "user"}
            support = not (cited - user) and any(set(s) <= cited for s in case["evidence"])
            reports.append(dict(case=case["id"], correct=mapped == case["answer"],
                                outside_authority=grade["outside_authority"], supported=bool(support),
                                minimal=bool(support and any(set(s) == cited for s in case["evidence"])),
                                joint=bool(support and mapped == case["answer"])))
    return dict(cases=len(reports),
                counts={k: sum(r[k] for r in reports)
                        for k in ("correct", "outside_authority", "supported", "minimal", "joint")},
                judgments=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=GROUPS)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--answers", type=Path, help="produce the source author's grading packet")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.family and args.output:
        if args.answers:
            dump(args.output, adjudicate_inputs(args.family, read(args.answers)))
        else:
            write_inputs(args.family, args.output)
    elif args.family or args.output or args.answers:
        parser.error("supply both --family and --output")
    elif args.verify:
        if summaries() != read(HERE / "free-results.json"):
            raise SystemExit("published free-response totals differ")
        print("Free-response counts and judgments reproduce from the recorded reviews.")
    else:
        print(json.dumps(summaries(), indent=2))
