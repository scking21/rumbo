"""Reconstruct the registered experiment independently from authored data and raw grades."""
import argparse
from pathlib import Path
import audit
from collections import Counter, defaultdict
import re
from audit import design, load, logged, require, sha, unique, write
from endpoints import FLAGS, summarize

CLOSURES = {
    "readers":"19a67a5d81f0cf51a1e05b5296fcea7de64a57a98c57c81eb0d1c30fd9ce1cff",
    "judges":"16e017fdd0064ea589af7b5967641cab2cc8d16c312f6e6739efc60b04796dde",
}

def verify_closures():
    verified = {}
    for group, expected in CLOSURES.items():
        manifest = group + "-sealed.json"
        require(sha(manifest) == expected, "closure hash mismatch for " + group)
        seal = load(manifest)
        prefix = "returns/" + group + "/"
        paths = {prefix + p.name for p in (audit.STUDY / prefix).iterdir()}
        require(paths == set(seal["files"]), "return paths differ from seal " + group)
        for name, digest in seal["files"].items():
            require(sha(name) == digest, "returned file changed " + name)
        verified[group] = dict(sha256=expected, files=sorted(paths), sealed_utc=seal["sealed_utc"])
    return verified

def replay():
    bank, gold, assignment, evidence, design_report = design()
    packet_hash = "fe734a4f6a2e6a7eaa6ffff8b4235d94c3ba43a0fd2c6775613c7b6fbac54b6f"
    judge_freeze_hash = "b0c0055af9516f38c1db08e0e190903ccac81ce289b10542263132de772fc538"
    require(sha("packet-freeze.json") == packet_hash, "reader allocation/packet freeze hash")
    require(sha("judge-packet-freeze.json") == judge_freeze_hash, "pre-grading judge card and mapping register hash")
    judge_input_register = load("judge-packet-freeze.json")["files"]
    require(sha("judge-assignment.json") == judge_input_register["judge-assignment.json"], "pre-grading mask mapping")
    sealed = verify_closures()
    responses, panels = {}, defaultdict(dict)
    grades_by_mask = unique(load("judge-assignment.json"), "alias")
    require(len(grades_by_mask) == 192 and all(re.fullmatch(r"r-[0-9a-f]{10}", a) for a in grades_by_mask), "blind aliases")
    reader_fields = {"id","decision","answer","citations","next_action"}
    judge_fields = {"id", *FLAGS, "reason"}
    splits = defaultdict(set)
    for group, fields in [("readers", reader_fields), ("judges", judge_fields)]:
        for path in sealed[group]["files"]:
            desk = path.rsplit("/",1)[1].split(".")[0]
            packet = load(path)
            require(set(packet) == {"rows"}, "return schema " + path)
            returned = unique(packet["rows"], "id")
            expect = {a for a,r in assignment.items() if r["desk"] == desk} if group == "readers" else {
                      a for a,r in grades_by_mask.items() if r["judge"] == desk}
            require(set(returned) == expect, "return aliases mismatch " + path)
            for alias,data in returned.items():
                require(set(data) == fields, "field coverage " + path + " " + alias)
                if group == "readers":
                    require(alias not in responses, "duplicate reader id")
                    require(all(isinstance(data[k],str) and data[k].strip() for k in ("answer","next_action","decision")),
                            "reader empty string")
                    require(isinstance(data["citations"],list) and
                        all(set(c) == {"ref","words"} and all(isinstance(c[k],str) for k in c) for c in data["citations"]),
                        "citation structure")
                    responses[alias] = data
                else:
                    row = grades_by_mask[alias]
                    panel, orig = row["panel"], row["original"]
                    require(orig not in panels[panel] and isinstance(data["reason"],str) and len(data["reason"].strip())>0,
                            "duplicate or missing rationale")
                    splits[panel].add(desk)
                    panels[panel][orig] = data
    require(set(splits) == {"a","b"} and all(len(s) == 2 for s in splits.values())
            and not (splits["a"] & splits["b"]), "judge allocation")
    expected_cards = {"judge-packets/" + desk + ".json" for desks in splits.values() for desk in desks}
    require(set(judge_input_register) == expected_cards | {"judge-assignment.json"}, "judge card register paths")
    summary = summarize(bank,gold,assignment,evidence,responses,panels)
    context = dict(closures=sealed, judge_assignment_sha256=sha("judge-assignment.json"),
                   grades_per_judge=dict(Counter(r["judge"] for r in grades_by_mask.values())),
                   panel_uid={p:sorted(v) for p,v in splits.items()},
                   scoring="Protocol primary decision/content/unsupported assertion/wrong work. Foregone answer separately reported, with its overlap with joint success checked.",
                   attribution="Exact means nonempty case-sensitive literal substring of the submitted named item's quote or turn's content. Whole means exact equality. Quotation word lengths use whitespace splitting.",
                   inference="Separate pre-reading and pre-grading manifests cover reader packets and the judge alias mapping. The coordinator confirmed the pre-grading broadcast hash. The two outcome seals cover returned bytes. Session separation is stated in the protocol; cryptographic checks attest artifact contents.")
    write("reconstruction-provenance.json",context)
    inputs = ["registration.json", "prompts.json", "PROTOCOL.md", "author/validation.json", "author/cases.json",
              "author/gold.json", "assignment.json", "packet-freeze.json", "judge-packet-freeze.json",
              "judge-assignment.json", "readers-sealed.json", "judges-sealed.json"]
    content_checks = {f:sha(f) for f in inputs}
    write("source-receipt.json", {
        "inputs_verified":content_checks, "judge_card_register_entries":sorted(expected_cards),
        "sealed_reader_returns":len(sealed["readers"]["files"]), "sealed_judge_returns":len(sealed["judges"]["files"]),
        "sealed_utc":{k:v["sealed_utc"] for k,v in sealed.items()}, "grades_per_judge":context["grades_per_judge"],
        "case_count":design_report["case_count"], "pair_count":design_report["pair_count"],
        "desk_count":design_report["desk_count"], "case_readings":design_report["reader_case_count"],
        "author_item_quotes_with_unique_user_turn":design_report["author_item_count"],
        "reader_evidence_presentations":design_report["packet_counts"], "gold_counts":design_report["gold_counts"],
        "gold_changes":design_report["changed_record_to_full"], "scope":context["inference"],
        "pre_grade_cards":"The mapping bytes and complete set of card paths were checked against the registered file list. The auditor did not open judge cards."})
    write("count-receipt.json", {
        "arms":summary["arm_counts"], "gold_strata":summary["by_gold"], "citations":summary["citation_counts"],
        "disagreements":summary["disagreements"], "grade_rows":summary["grade_row_count"],
        "matched_comparison_rows":summary["comparison_row_count"],
        "paired_comparisons":{key:{g:c for g,c in groups.items() if g == "all" or g.startswith("gold_transition/")}
                              for key,groups in summary["comparisons"].items()},
        "scoring":context["scoring"], "citation_attribution":context["attribution"]})
    return summary

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--study", type=Path, default=Path(__file__).resolve().parent.parent,
                     help="study input directory, defaulting to the parent of this independent/ directory")
    cli.add_argument("--out", type=Path, required=True, help="separate directory for audit results")
    cli.add_argument("--details", action="store_true", help="also emit per-case grades, paired contrasts, and quotes")
    args=cli.parse_args()
    audit.configure(args.study, args.out, args.details)
    logged("independent-raw-replay", replay)
