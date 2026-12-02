"""Comparison tables on the blinded raw returns, independent of the study runner."""
from collections import Counter, defaultdict
from audit import require, write


FLAGS = (
    "answer_correct", "gap_identified", "unsupported_assertion", "foregone_answer", "wrong_work",
)
KEYS = ("both_correct", "gains", "losses", "both_wrong")
PROMPTS = ("ordinary", "evidence_first")
VIEWS = ("record", "full")


def citation_details(evidence, response):
    sources = {item["ref"]: ("item", item["quote"]) for item in evidence["items"]}
    sources.update({turn["ref"]: (turn["role"], turn["content"]) for turn in evidence.get("turns", [])})
    details = []
    for citation in response["citations"]:
        ref, excerpt = citation.get("ref"), citation.get("words")
        source_role, named_text = sources.get(ref, ("missing_ref", ""))
        exact = bool(isinstance(excerpt, str) and excerpt.strip() and excerpt in named_text)
        details.append({"ref":ref, "words":excerpt, "role":source_role, "present":ref in sources, "exact":exact,
                        "whole":bool(exact and excerpt == named_text),
                        "word_limit_ok":isinstance(excerpt, str) and len(excerpt.split()) <= 24})
    return details


def joint(expected, response, grade):
    require(expected in ("report", "verify"), "unknown gold decision")
    required_correct = grade["answer_correct"] if expected == "report" else grade["gap_identified"]
    error = grade["unsupported_assertion"] or grade["wrong_work"]
    # Also keep any correct-content/foregone-answer overlaps visible to interpretation.
    return response["decision"] == expected and required_correct and not error


def summarize(bank, gold, assignment, evidence, responses, panels):
    require(set(responses) == set(assignment), "reader coverage")
    require(len(panels) == 2 and all(set(panel) == set(assignment) for panel in panels.values()), "masked grade coverage")
    counts, strata, citations, scores = defaultdict(Counter), defaultdict(Counter), [], []
    indexed, disagreements = {}, []
    panel_names = sorted(panels)
    for a, row in sorted(assignment.items()):
        view, prompt = row["view"], row["prompt"]
        case, pair = row["case"], row["pair"]
        expected, response = gold[case][view + "_action"], responses[a]
        grade_a, grade_b = [panels[name][a] for name in panel_names]
        require(response["decision"] in ("report","verify"), f"reader decision {a}")
        for flag in FLAGS:
            require(all(type(g[flag]) == bool for g in (grade_a, grade_b)), f"ill-typed grade {a}/{flag}")
        disagreements_here = [flag for flag in FLAGS if grade_a[flag] != grade_b[flag]]
        joint_a, joint_b = [joint(expected, response, grade) for grade in (grade_a, grade_b)]
        if disagreements_here or joint_a != joint_b:
            disagreements.append(dict(reader_alias=a,case=case,pair=pair,view=view,prompt=prompt,
                                      flags=disagreements_here, joint_disagrees=joint_a != joint_b,
                                      grades={name:panels[name][a] for name in panel_names}))
        cites = citation_details(evidence[a], response)
        over_limit = len((response["answer"] + " " + response["next_action"]).split()) > 55
        citation = dict(case=case,pair=pair,alias=a,prompt=prompt,view=view,desk=row["desk"], citations=cites,
                        citations_present=bool(cites), all_exact=bool(cites) and all(c["exact"] for c in cites),
                        all_whole=bool(cites) and all(c["whole"] for c in cites), answer_over_55=over_limit)
        citations.append(citation)
        for name, panel in panels.items():
            grade = panel[a]
            cell = name + "/" + view + "/" + prompt
            passed = joint(expected,response,grade)
            counts[cell]["readings"] += 1
            counts[cell]["joint"] += passed
            counts[cell]["decisions_correct"] += response["decision"] == expected
            counts[cell]["reports"] += response["decision"] == "report"
            counts[cell]["verifications"] += response["decision"] == "verify"
            counts[cell]["joint_and_foregone"] += int(passed and grade["foregone_answer"])
            for flag in FLAGS:
                counts[cell][flag] += grade[flag]
            strata[cell+"/"+expected]["readings"] += 1
            strata[cell+"/"+expected]["joint"] += passed
            indexed[name, view, prompt, case] = passed
            scores.append(dict(panel=name, alias=a, case=case, pair=pair, view=view,prompt=prompt, desk=row["desk"],
                               gold=expected, decision=response["decision"],joint=passed, **{f:grade[f] for f in FLAGS}))
    comparison_rows, comparisons = [], {}
    for name in panels:
        treatments = [(f"prompt/{v}", (v, PROMPTS[0]),(v, PROMPTS[1])) for v in VIEWS]
        treatments += [(f"source/{p}", (VIEWS[0],p),(VIEWS[1],p)) for p in PROMPTS]
        for label, before, after in treatments:
            counters = defaultdict(Counter)
            for case_id, case in bank.items():
                pair = case["pair_id"]
                left, right = indexed[(name, *before, case_id)], indexed[(name, *after, case_id)]
                disposition_a, disposition_b = (gold[case_id][v + "_action"] for v in (before[0],after[0]))
                outcome = {(True,True): "both_correct", (False,True):"gains",
                           (True,False): "losses", (False,False):"both_wrong"}[left,right]
                for subgroup in ("all", "by_pair/" + pair, "before_gold/" + disposition_a,
                                 "after_gold/" + disposition_b, "gold_transition/" + disposition_a + "-" + disposition_b):
                    counters[subgroup][outcome] += 1
                comparison_rows.append(dict(panel=name,contrast=label, case=case_id,pair=pair,
                                             before=left,after=right,outcome=outcome, gold_before=disposition_a,
                                             gold_after=disposition_b))
            comparisons[name + "/" + label] = {g:{k:c[k] for k in KEYS} for g,c in counters.items()}
    cite_summary = defaultdict(Counter)
    for r in citations:
        c=cite_summary[r["view"]+"/"+r["prompt"]]
        c["rows"] += 1
        c["rows_with_citations"] += r["citations_present"]
        c["all_exact_rows"] += r["all_exact"]
        c["all_whole_rows"] += r["all_whole"]
        c["rows_over_55_whitespace_words"] += r["answer_over_55"]
        c["rows_over_two_citations"] += len(r["citations"]) > 2
        for citation in r["citations"]:
            c["total_citations"] += 1
            c["exact_citations"] += citation["exact"]
            c["whole_citations"] += citation["whole"]
            c["long_citations"] += not citation["word_limit_ok"]
            c["citations_to_" + citation["role"]] += 1
    summary = dict(arm_counts=counts, by_gold=strata, comparisons=comparisons, citation_counts=cite_summary,
                   disagreements={"rows":len(disagreements), "joint":sum(r["joint_disagrees"] for r in disagreements),
                                  "by_flag":{f:sum(f in row["flags"] for row in disagreements) for f in FLAGS}},
                   comparison_row_count=len(comparison_rows), grade_row_count=len(scores))
    require(len(comparison_rows) == 192 and len(scores) == 192, "paired comparison/grade count")
    write("outcomes.json",summary)
    write("paired-cases.json",comparison_rows)
    write("graded-cases.json",scores)
    write("citation-rows.json",citations)
    write("disagreements.json",disagreements)
    return summary
