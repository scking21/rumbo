"""Tabulate multi-turn eval runs: grader pass counts, Stop blocks, write holds, record ids named and cost per arm.

usage: python3 scripts/eval_summary.py LABEL=DIR [LABEL=DIR ...] [--coverage] [--compare A B [--k N]]

Each DIR holds the summary.json that scripts/claude_multiturn_eval.py writes.
Use --coverage for recorded-row denominators and rubric scope instead.
Use --compare A B to test label B against label A within each case and model:
exact tests, an anytime valid stop rule, and pass@k beside pass^k (k=3 by default).
Give the same LABEL to several DIRs to pool them into one column, such as a
run and a later run of the cases it did not have. Prints two markdown tables
and each arm's cost; an incomplete session counts in "complete sessions" only.
"""
import collections
import hashlib
import json
import os
import re
import sys

if __package__:
    from .eval_session_paths import identity, project_identity
    from . import eval_stats
else:
    from eval_session_paths import identity, project_identity
    import eval_stats


def load(folder):
    with open(os.path.join(folder, "summary.json"), encoding="utf-8") as handle:
        return json.load(handle)


def tabulate(arms):
    """(labels, table, costs, failures) for [(label, folder), ...]; table[case][label] holds the counts."""
    table = collections.OrderedDict()
    costs = collections.OrderedDict()
    failures = []
    for label, folder in arms:
        costs.setdefault(label, 0.0)
        for row in load(folder)["sessions"]:
            case = os.path.basename(os.path.normpath(row["case"]))
            entry = table.setdefault(case, {}).setdefault(label, {
                "runs": 0, "complete": 0, "passed": collections.Counter(), "graded": collections.Counter(),
                "blocks": 0, "holds": 0, "naming": 0})
            entry["runs"] += 1
            costs[label] += row.get("cost") or 0
            if row.get("failure"):
                failures.append((label, case, row["run"], row["failure"]))
                continue
            entry["complete"] += 1
            entry["blocks"] += len(row.get("blocks") or [])
            entry["holds"] += len(row.get("holds") or [])
            entry["naming"] += bool(row.get("naming_ids"))
            for name, verdict in (row.get("graders") or {}).items():
                # ERROR, MISSING and SKIPPED are not verdicts on the session.
                if verdict in ("PASS", "FAIL"):
                    entry["graded"][name] += 1
                    entry["passed"][name] += verdict == "PASS"
    return list(costs), table, costs, failures


def _span(interval):
    return "" if not interval else " [%d to %d%%]" % (round(interval[0] * 100), round(interval[1] * 100))


def _cell(passed, graded):
    return "%d/%d%s" % (passed, graded, _span(eval_stats.wilson(passed, graded)))


def sessions_by_stratum(arms):
    """{label: {(case, model): [(run, every grader passed, passes, gradings)]}} for complete, graded sessions."""
    found = collections.OrderedDict()
    for label, folder in arms:
        data = load(folder)
        model = data.get("model") if isinstance(data.get("model"), str) else "-"
        strata = found.setdefault(label, collections.OrderedDict())
        for row in data["sessions"]:
            if row.get("failure"):
                continue
            verdicts = [v for v in (row.get("graders") or {}).values() if v in ("PASS", "FAIL")]
            if not verdicts:
                continue
            case = os.path.basename(os.path.normpath(row["case"]))
            passes = sum(v == "PASS" for v in verdicts)
            strata.setdefault((case, model), []).append((row.get("run") or 0, passes == len(verdicts), passes,
                                                         len(verdicts)))
    return found


def arm_lines(arms):
    """Per label: sessions where every grader passed, and the grader pass share with the session as the unit."""
    out = []
    for label, strata in sessions_by_stratum(arms).items():
        rows = [row for runs in strata.values() for row in runs]
        if not rows:
            continue
        whole = sum(row[1] for row in rows)
        pooled = eval_stats.session_interval([(row[2], row[3]) for row in rows])
        passes, gradings = sum(row[2] for row in rows), sum(row[3] for row in rows)
        out.append("%s: every grader passed in %s sessions; gradings passed %d/%d (%d%%%s, session as the unit)" %
                   (label, _cell(whole, len(rows)), passes, gradings, round(100 * passes / gradings),
                    _span(pooled[:2])))
    if out:
        out.append("Brackets are 95% Wilson intervals; a cell's unit is the session. Pooled lines mix cases with "
                   "different run counts, so compare versions with --compare, not with them.")
    return out


def compare(arms, first, second, k=3, alpha=0.05):
    """Text comparing label `second` (B) with label `first` (A) within each case and model."""
    strata = sessions_by_stratum(arms)
    if first not in strata or second not in strata:
        return None
    a_side, b_side = strata[first], strata[second]
    keys = [key for key in a_side if key in b_side]
    out = ["Comparison: %s (B) against %s (A), within each case and model. Unit: a complete session; it passes "
           "when every PASS/FAIL grader passed." % (second, first),
           "| Case | Model | A passed | B passed | exact p, B better | A pass@%d | A pass^%d | B pass@%d | B pass^%d |"
           % (k, k, k, k), "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]

    def show(value):
        return "n/a" if value is None else "%.2f" % value

    cells, sequence = [], []
    for key in keys:
        a_runs, b_runs = sorted(a_side[key]), sorted(b_side[key])
        a, n_a = sum(row[1] for row in a_runs), len(a_runs)
        b, n_b = sum(row[1] for row in b_runs), len(b_runs)
        cells.append((a, n_a, b, n_b))
        out.append("| %s | %s | %s | %s | %.3f | %s | %s | %s | %s |" %
                   (key[0], key[1], _cell(a, n_a), _cell(b, n_b), eval_stats.fisher_one_sided(a, n_a, b, n_b),
                    show(eval_stats.pass_at_k(a, n_a, k)), show(eval_stats.pass_hat_k(a, n_a, k)),
                    show(eval_stats.pass_at_k(b, n_b, k)), show(eval_stats.pass_hat_k(b, n_b, k))))
        sequence.append([int(y[1]) - int(x[1]) for x, y in zip(a_runs, b_runs)])
    if not keys:
        out.append("No case and model has complete sessions in both labels.")
        return "\n".join(out)
    observed, expected, upper, lower, two = eval_stats.stratified_exact(cells)
    out.append("")
    out.append("Exact test across %d case and model strata: B passed %d sessions where %.1f were expected with no "
               "difference; one sided p %.3f (B better), %.3f (A better); two sided p %.3f." %
               (len(keys), observed, expected, upper, lower, two))
    # Pairs: the i-th A and i-th B session (by run number) of a stratum, taken round robin across strata.
    ordered = [pairs[i] for i in range(max(len(p) for p in sequence)) for pairs in sequence if i < len(pairs)]
    decision, where, e_b, e_a = eval_stats.sequential_decision(ordered, alpha)
    discordant = sum(1 for x in ordered if x)
    if decision:
        out.append("Anytime valid stop rule (e value %d or more for either side): %s, reached at pair %d of %d. "
                   "Stopping there keeps the chance of a false win at or below %d%%." %
                   (2 / alpha, decision, where, len(ordered), round(alpha * 100)))
    else:
        out.append("Anytime valid stop rule: no decision after %d pairs (%d discordant); e value %.2f for B, %.2f "
                   "for A, and either needs %d. Keep running, or stop and report no clear difference." %
                   (len(ordered), discordant, e_b, e_a, 2 / alpha))
    return "\n".join(out)


def render(arms):
    labels, table, costs, failures = tabulate(arms)
    out = ["| Case | Grader | " + " | ".join(labels) + " |", "| --- | --- | " + " | ".join("---" for _ in labels) + " |"]
    for case, by_arm in table.items():
        for name in sorted({name for entry in by_arm.values() for name in entry["graded"]}):
            cells = []
            for label in labels:
                entry = by_arm.get(label)
                cells.append(_cell(entry["passed"][name], entry["graded"][name])
                             if entry and entry["graded"][name] else "-")
            out.append("| %s | %s | %s |" % (case, name, " | ".join(cells)))
    out += ["", "| Case | Measure | " + " | ".join(labels) + " |", "| --- | --- | " + " | ".join("---" for _ in labels) + " |"]
    for case, by_arm in table.items():
        for measure, title in (("complete", "complete sessions"), ("blocks", "Stop blocks"),
                               ("holds", "write holds"), ("naming", "sessions naming a record id")):
            cells = []
            for label in labels:
                entry = by_arm.get(label)
                if not entry:
                    cells.append("-")
                elif measure == "complete":
                    cells.append("%d/%d" % (entry["complete"], entry["runs"]))
                else:
                    cells.append(str(entry[measure]))
            out.append("| %s | %s | %s |" % (case, title, " | ".join(cells)))
    out.append("")
    out += arm_lines(arms)
    out += ["%s total cost: $%.2f" % (label, costs[label]) for label in labels]
    out += ["INCOMPLETE %s %s run %d: %s" % failure for failure in failures]
    return "\n".join(out)



def _pinned(value):
    """Only an explicit data producer pin; do not infer history from files on disk."""
    if not isinstance(value, dict):
        return None
    digest, kind = value.get("rubric_text_sha256"), value.get("kind")
    judge = value.get("requested_judge")
    if (not isinstance(digest, str) or re.fullmatch("[0-9a-f]{64}", digest) is None
            or not isinstance(kind, str) or not kind or "requested_judge" not in value
            or (kind == "llm" and (not isinstance(judge, str) or not judge))
            or (kind != "llm" and judge is not None)):
        return None
    return digest, kind, judge


def effective_source(pin):
    """Never use a whole-prompt hash as rule identity: the document is an outcome, not the rule."""
    if not isinstance(pin, dict) or "source_scope" not in pin:
        return "not recorded", None
    r = pin["source_scope"]
    if not isinstance(r, dict) or r.get("schema") != "rumbo-source-scope/v1" or r.get("context_mode") != "case_owner_turns":
        return "invalid", None
    if r.get("status") == "unobserved":
        return "unobserved", None
    if (r.get("status") != "observed" or not isinstance(r.get("file"), str) or not r["file"]
            or not isinstance(r.get("requested_judge"), str) or not r["requested_judge"]
            or r["requested_judge"] != pin.get("requested_judge") or _pinned(pin) is None
            or any(not isinstance(r.get(k), str) or re.fullmatch("[0-9a-f]{64}", r[k]) is None
                   for k in ("criterion_sha256", "document_sha256", "judge_request_sha256", "owner_turns_sha256"))):
        return "invalid", None
    return "observed", (_pinned(pin), r["criterion_sha256"], r["owner_turns_sha256"], r["file"])


def coverage(arms):
    """Describe recorded rows and rule scope; never manufacture a launch roster or paired trial."""
    groups, names, scopes = {}, {}, {}
    sources, arm_rows, path_groups = {}, {}, collections.defaultdict(set)
    effective, source_counts, touched = {}, {}, set()
    input_errors, notes = [], []
    unavailable = collections.Counter()
    for label, folder in arms:
        arm_rows.setdefault(label, 0)
        key = identity(os.path.join(folder, "summary.json"))
        source = sources.setdefault(key, {"folder": folder, "labels": set()})
        if label in source["labels"]:
            notes.append("Repeated summary under %s counted only once." % label)
        source["labels"].add(label)
    material = []
    shared_projects = collections.Counter()
    transcript_refs = collections.Counter()
    for source in sources.values():
        try:
            rows = load(source["folder"])["sessions"]
            if not isinstance(rows, list):
                raise ValueError("session list missing")
            observations = []
            for row in rows:
                if (not isinstance(row, dict) or not isinstance(row.get("case"), str)
                        or type(row.get("run")) is not int or row["run"] < 1
                        or (row.get("graders") is not None and not isinstance(row["graders"], dict))
                        or (row.get("failure") is not None and not isinstance(row["failure"], str))):
                    raise ValueError("invalid session row")
                observations.append((row, project_identity(source["folder"], row)))
        except (OSError, ValueError, KeyError, TypeError) as error:
            unavailable.update(source["labels"])
            input_errors.append("%s: summary unavailable or invalid (%s); launches and outcomes unknown."
                                % (", ".join(sorted(source["labels"])), type(error).__name__))
            continue
        shared_projects.update(key for _, key in observations)
        # A regraded copy can be in another folder with a different project inode.
        # Compare only the recorded absolute reference, never open a transcript here.
        for row, _ in observations:
            transcript = row.get("transcript")
            if isinstance(transcript, str) and os.path.isabs(transcript):
                transcript_refs[transcript] += 1
        if len(source["labels"]) > 1:
            notes.append("One summary is used under different arm labels; those rows are not independent "
                         "and are excluded from scored outcomes in each arm.")
        material.append((source["labels"], observations))
    for labels, observations in material:
        for label in sorted(labels):
            for row, key in observations:
                arm_rows[label] += 1
                case = row["case"]
                path_groups[os.path.basename(os.path.normpath(case))].add(case)
                group = groups.setdefault((label, case), {"rows": 0, "incomplete": 0, "cancelled": 0,
                                              "ambiguous": 0, "unresolved": 0, "no_outputs": 0,
                                              "by_grader": collections.defaultdict(collections.Counter),
                                              "by_scope": collections.defaultdict(lambda: collections.defaultdict(collections.Counter))})
                group["rows"] += 1
                if shared_projects[key] > 1 or len(labels) > 1:
                    group["ambiguous"] += 1
                    continue
                if row.get("unresolved_case_regrade"):
                    group["unresolved"] += 1
                    continue  # Prior scores are historical, not evidence of a completed current regrade.
                if row.get("failure"):
                    group["incomplete"] += 1
                    # Match only an explicit status, not a guess from missing output.
                    group["cancelled"] += str(row["failure"]).strip().lower() in ("canceled", "cancelled")
                    continue  # A stale verdict on an incomplete session is not an outcome.
                grades = row.get("graders") or {}
                group["no_outputs"] += not grades
                pins = row.get("grader_scopes")
                for name, verdict in grades.items():
                    names.setdefault(case, set()).add(name)
                    counts = group["by_grader"][name]
                    category = verdict if verdict in ("PASS", "FAIL", "ERROR", "MISSING", "SKIPPED") else "OTHER"
                    counts[category] += 1
                    metadata = pins.get(name) if isinstance(pins, dict) else None
                    status, context = effective_source(metadata)
                    unresolved_regrade = row.get("unresolved_regrade")
                    if isinstance(unresolved_regrade, list) and name in unresolved_regrade:
                        status, context = "unobserved", None
                        notes.append("A selected grader emitted no result on the latest regrade; "
                                     "its previous verdict and evidence are historical, not a fresh check.")
                    if status != "not recorded":
                        touched.add((case, name))
                    source_counts.setdefault((label, case, name), collections.Counter())[status] += 1
                    if context:
                        effective.setdefault((case, name), set()).add(context)
                    pin = _pinned(metadata)
                    group["by_scope"][name][pin][category] += 1
                    if pin is None:
                        counts["unpinned"] += 1
                    else:
                        scopes.setdefault((case, name), set()).add(pin)
    out = ["Coverage of supplied summary rows, not all launches or all required outcomes.",
           "Rows from different arms are not paired. Only PASS and FAIL are scored.",
           "Rule scope compares normalized rubric text, type, and requested judge only; "
           "not grader code, model revision, or comparable run populations.",
           "No recorded grader key does not establish that a check was required or run.",
           "Physically separate batch copies can look like fresh runs; distinct execution is not verified.",
           "A source receipt identifies a grader input, not the past delivery of that input to the worker.", ""]
    repeated_refs = [n for n in transcript_refs.values() if n > 1]
    if repeated_refs:
        out.append("%d recorded rows reuse %d absolute transcript reference(s): grading observations "
                   "are not independent replications of agent execution. The report did not open the transcripts."
                   % (sum(repeated_refs), len(repeated_refs)))
    out.extend(input_errors)
    for label, count in arm_rows.items():
        if unavailable[label]:
            out.append("%s: %d recorded session rows from readable summaries; %d unavailable; total unknown."
                       % (label, count, unavailable[label]))
        else:
            out.append("%s: %d recorded session rows across its supplied summaries." % (label, count))
    out.append("")
    for (label, case), group in groups.items():
        title = os.path.basename(os.path.normpath(case))
        if len(path_groups[title]) > 1:
            # Distinguish colliding recorded case paths without printing a user's filesystem path.
            title += " [case path " + hashlib.sha256(case.encode()).hexdigest()[:16] + "]"
        n, inc, ambiguous = group["rows"], group["incomplete"], group["ambiguous"]
        complete = n - inc - ambiguous - group["unresolved"]
        out.append("%s | %s: %d recorded rows; %d incomplete; %d without grader outputs among %d complete rows."
                   % (label, title, n, inc, group["no_outputs"], complete))
        if ambiguous:
            out.append("  Excluded %d ambiguous rows sharing a project or summary; no verdict attributed." % ambiguous)
        if group["unresolved"]:
            out.append("  Excluded %d historical rows: latest regrade could not establish the case evidence."
                       % group["unresolved"])
        if group["cancelled"]:
            out.append("  Explicitly canceled or cancelled: %d of the incomplete rows." % group["cancelled"])
        for name in sorted(names.get(case, ())):
            c = group["by_grader"][name]
            total = sum(c[k] for k in ("PASS", "FAIL", "ERROR", "MISSING", "SKIPPED", "OTHER"))
            pins = scopes.get((case, name), set())
            scope = "%d distinct pinned scope(s) across supplied arms for this case and grader" % len(pins)
            if len(pins) > 1:
                scope += " (MIXED; do not pool as one rule)"
            out.append("  %s: PASS %d, FAIL %d; unscored ERROR %d, MISSING %d, SKIPPED %d, other %d; "
                       "not emitted on %d complete rows; %d/%d emitted results unpinned; %s."
                       % (name, c["PASS"], c["FAIL"], c["ERROR"], c["MISSING"], c["SKIPPED"], c["OTHER"],
                          complete - total, c["unpinned"], total, scope))
            if len(pins) > 1 or (pins and c["unpinned"]):
                for pin, split in group["by_scope"][name].items():
                    label_pin = ("rubric %s; type=%s; requested judge=%s" % (pin[0], pin[1], pin[2] or "n/a")
                                 if pin else "unpinned")
                    out.append("    [%s]: %d PASS, %d FAIL, %d unscored."
                               % (label_pin, split["PASS"], split["FAIL"],
                                  sum(split.values()) - split["PASS"] - split["FAIL"]))
            if (case, name) in touched:
                counts = source_counts.get((label, case, name), {})
                known = len(effective.get((case, name), ()))
                out.append("    Owner-source audit: %d distinct effective criterion/target/scope(s) across supplied arms; "
                           "%d recorded here, %d unobserved, %d invalid, %d without a source receipt."
                           % (known, counts.get("observed", 0), counts.get("unobserved", 0), counts.get("invalid", 0),
                              counts.get("not recorded", 0)))
                if known > 1:
                    out.append("    SOURCE INPUTS DIFFER: check whether the change affects the task before comparing. An unrelated aside also changes a digest.")
                if any(counts.get(k, 0) for k in ("unobserved", "invalid", "not recorded")):
                    out.append("    Missing source history is not a match and cannot establish equivalence.")
    return "\n".join(out + list(dict.fromkeys(notes))), bool(input_errors)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    want_coverage = "--coverage" in args
    pair, k = None, 3
    if "--compare" in args:
        at = args.index("--compare")
        pair = args[at + 1:at + 3]
        del args[at:at + 3]
    if "--k" in args:
        at = args.index("--k")
        value = args[at + 1] if at + 1 < len(args) else ""
        del args[at:at + 2]
        k = int(value) if value.isdigit() and int(value) > 0 else 0
    arms = [arg.split("=", 1) for arg in args if arg != "--coverage"]
    if (not arms or any(len(arm) != 2 or not arm[0] or not arm[1] for arm in arms)
            or (pair is not None and len(pair) != 2) or not k):
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    if pair is not None:
        text = compare(arms, pair[0], pair[1], k)
        if text is None:
            print("UNKNOWN_LABEL: --compare needs two labels given as LABEL=DIR", file=sys.stderr)
            return 2
        print(text)
        return 0
    if want_coverage:
        report, incomplete_input = coverage(arms)
        print(report)
        return 2 if incomplete_input else 0
    print(render(arms))
    return 0


if __name__ == "__main__":
    sys.exit(main())
