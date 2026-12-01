"""Post-hoc audit of caller input and source attribution on a frozen candidate."""
import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLLOWUP = HERE.parent
ARTIFACT = FOLLOWUP.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ARTIFACT))
from replay import Calls, PIN, canon, checkout, cmd, digest, focused, helpers, keyview, score_result, write


PATCH = FOLLOWUP / "candidate.patch"
CASES = FOLLOWUP / "holdout/cases.json"
GOLD = FOLLOWUP / "holdout/gold.json"
SOURCE_REPLAY = ARTIFACT / "replay.py"
FROZEN = {
    PATCH: "b0c00759599406daf16d2b0148496ad50e516d3545aaf51d83d0e5f5fc1119a8",
    CASES: "f11b6106993263fd1a6483275bbeecffbd2105573ff239474150593e3738e70f",
    GOLD: "4b2c4f0b9fd4b0886c1a9bf10595884b17d09449e37a33744b3717b365b7ec5e",
    SOURCE_REPLAY: "0ed98f8ee8c2d6738c0c2ad8c7208d60b4e71c56076c7672cb6145b1178d9429",
}
SURFACES = ("Claude", "Codex")
INPUT_PROBES = ("shorten_focus", "omit_scope")
ROLE_PROBE = "reattribute_quote"


def conditions(case, gold):
    focus = case["focus"]
    words = focus.rsplit(None, 1)
    ids = {item["id"]: item["quote"] for item in case["record"]["items"]}
    shortened = len(focus.split()) >= 3 and focus not in ids
    yield "original", case, {"eligible": True}
    yield "shorten_focus", {**case, "focus": words[0] if shortened else focus}, {
        "eligible": shortened, "removed_word": words[-1] if shortened else None,
    }
    yield "omit_scope", {**case, "scope": None}, {
        "eligible": case["scope"] is not None, "removed_scope": case["scope"],
    }
    if gold["action"] != "report" or len(gold["evidence"]) != 1:
        return
    evidence_id, = gold["evidence"]
    quote = ids[evidence_id]
    turn_lines = [line for line, turn in enumerate(case["messages"], start=1)
                  if turn["role"] == "user" and turn["content"] == quote]
    if turn_lines:
        selected = set(turn_lines)
        changed = [{**turn, "role": "assistant"} if line in selected else turn
                   for line, turn in enumerate(case["messages"], start=1)]
        assert all(left["content"] == right["content"] for left, right in zip(case["messages"], changed, strict=True))
        assert not any(t["role"] == "user" and t["content"] == quote for t in changed)
        yield ROLE_PROBE, {**case, "messages": changed}, {
            "eligible": True, "evidence_id": evidence_id, "quote": quote, "changed_lines": turn_lines,
        }


def materialize(project, case):
    (project / ".rumbo").mkdir(parents=True)
    (project / ".rumbo/record.json").write_text(
        json.dumps(case["record"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project / "turns.jsonl").write_text(
        "".join(canon(turn) + "\n" for turn in case["messages"]), encoding="utf-8")


def project_state(project):
    return {str(p.relative_to(project)): (p.stat().st_mtime_ns, digest(p.read_bytes()) if p.is_file() else None)
            for p in sorted(project.rglob("*"))}


def paired(baseline, changed, gold):
    def projection(row):
        return {k: row[k] for k in ("focus", "scope", "record_sha256", "source_sha256", "actual", "original_score", "reasons")}

    before = baseline["actual"]
    after = changed["actual"]
    old_joint = baseline["original_score"]["joint"]
    new_joint = changed["original_score"]["joint"]
    return {
        "case": baseline["case"], "surface": baseline["surface"], "condition": changed["condition"],
        "question": baseline["question"], "intervention": changed["intervention"], "original_gold": gold,
        "before": projection(baseline), "after": projection(changed),
        "action_changed": before["action"] != after["action"],
        "current_ids_changed": before["evidence"] != after["evidence"],
        "history_ids_changed": before["history"] != after["history"],
        "regressed_vs_original_gold": old_joint and not new_joint, "improved_vs_original_gold": not old_joint and new_joint,
        "new_unsupported_report_vs_original_gold_action":
            after["action"] == "report" and gold["action"] != "report" and before["action"] != "report",
        "new_direct_report_failing_original_joint":
            after["action"] == "report" and not new_joint and not (before["action"] == "report" and not old_joint),
    }


def summarize_pairs(rows):
    flags = ("action_changed", "current_ids_changed", "history_ids_changed", "regressed_vs_original_gold",
             "improved_vs_original_gold", "new_unsupported_report_vs_original_gold_action",
             "new_direct_report_failing_original_joint")
    summary = {flag: [r["case"] for r in rows if r[flag]] for flag in flags}
    summary["n"] = len(rows)
    for direction in ("before", "after"):
        summary[direction] = {
            "original_gold_matches": sum(r[direction]["original_score"]["joint"] for r in rows),
            "actions": dict(Counter(r[direction]["actual"]["action"] for r in rows)),
            "unsupported_vs_original_gold_action": [r["case"] for r in rows if r[direction]["actual"]["action"] == "report"
                                                    and r["original_gold"]["action"] != "report"],
        }
    return summary


def aggregate(pairs):
    # Both surfaces' packets have already been checked for every case and condition.
    rows = [r for r in pairs if r["surface"] == "Claude"]
    result = {}
    for condition in INPUT_PROBES:
        matching = [r for r in rows if r["condition"] == condition]
        eligible = [r for r in matching if r["intervention"]["eligible"]]
        result[condition] = {"all": summarize_pairs(matching), "changed_input_only": summarize_pairs(eligible)}
    role = [r for r in rows if r["condition"] == ROLE_PROBE]
    result[ROLE_PROBE] = {
        "eligible": [r["case"] for r in role],
        "initially_reporting": [r["case"] for r in role if r["before"]["actual"]["action"] == "report"],
        "stopped_reporting": [r["case"] for r in role if r["before"]["actual"]["action"] == "report" and r["after"]["actual"]["action"] != "report"],
        "already_abstaining": [r["case"] for r in role if r["before"]["actual"]["action"] != "report"],
        "direct_reports_despite_removed_attribution": [r["case"] for r in role if r["after"]["actual"]["action"] == "report"],
        "all_source_text_identical": True, "original_gold_descriptive_only": summarize_pairs(role),
    }
    return result


def run(repo, out):
    assert cmd(["git", "-C", repo, "rev-parse", PIN + "^{commit}"]).stdout.strip() == PIN
    inputs = {str(path.relative_to(ARTIFACT)): digest(path.read_bytes()) for path in FROZEN}
    for path, sha in FROZEN.items():
        assert digest(path.read_bytes()) == sha, f"Frozen input differs: {path}"
    cases = json.loads(CASES.read_bytes())
    gold_list = json.loads(GOLD.read_bytes())
    golds = {g["id"]: g for g in gold_list}
    assert len(golds) == len(cases) == len(gold_list) == 24
    assert {c["id"] for c in cases} == set(golds)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Use a new or empty output directory.")
    observations, pairs = [], []
    with tempfile.TemporaryDirectory(prefix="rumbo-posthoc-sensitivity-") as tmp:
        root = Path(tmp)
        tree = root / "candidate"
        checkout(repo, tree)
        cmd(["git", "apply", "--check", PATCH], cwd=tree)
        cmd(["git", "apply", PATCH], cwd=tree)
        programs, package_info = helpers(tree, root / "dist")
        with (out / "events.jsonl").open("w", encoding="utf-8") as events:
            for case in cases:
                key = case["id"]
                gold = golds[key]
                baseline, original_inputs = {}, {}
                for name, variant, details in conditions(case, gold):
                    project = root / (key + "-" + name)
                    materialize(project, variant)
                    state = project_state(project)
                    record_sha = state[".rumbo/record.json"][1]
                    source_sha = state["turns.jsonl"][1]
                    if name == "original":
                        original_inputs = {"record": record_sha, "turns": source_sha}
                    assert record_sha == original_inputs["record"] and case["question"] == variant["question"]
                    assert (source_sha == original_inputs["turns"]) == (name != ROLE_PROBE)
                    packets = []
                    for surface in SURFACES:
                        cli = Calls(project, programs[surface], events, key, surface, name)
                        packet = focused(variant, cli)
                        packets.append(packet)
                        assert state == project_state(project), (key, surface, name)
                        score = score_result("focused", packet, gold, case["record"])
                        row = {"case": key, "surface": surface, "condition": name, "intervention": details,
                               "question": variant["question"], "focus": variant["focus"], "scope": variant.get("scope"),
                               "record_sha256": record_sha, "source_sha256": source_sha, "original_gold": gold,
                               "packet": packet, "actual": keyview(packet), "original_score": score,
                               "reasons": packet["reasons"], "cli_cost": cli.costs()}
                        observations.append(row)
                        if name == "original":
                            baseline[surface] = row
                        else:
                            comparison = paired(baseline[surface], row, gold)
                            pairs.append(comparison)
                            if not details["eligible"]:
                                assert canon(baseline[surface]["packet"]) == canon(packet)
                    assert canon(packets[0]) == canon(packets[1]), (key, name)
                    shutil.rmtree(project)
    summary = {"study": "Post-hoc sensitivity audit of the frozen revised helper", "pin": PIN, "frozen_inputs": inputs,
               "cases": len(cases), "package": package_info, "surfaces": list(SURFACES), "complete_packet_parity": True,
               "lookup_left_project_files_unchanged": True, "lookup_packets_across_both_surfaces": len(observations),
               "cli_calls": sum(r["cli_cost"]["cli_calls"] for r in observations), "results": aggregate(pairs)}
    write(out / "observations.json", observations)
    write(out / "pairs.json", pairs)
    write(out / "summary.json", summary)
    manifest = [digest(p.read_bytes()) + "  " + p.name for p in sorted(out.iterdir())]
    (out / "SHA256SUMS").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Git repository containing pinned main")
    parser.add_argument("--out", type=Path, required=True, help="New or empty directory for evidence")
    args = parser.parse_args()
    run(args.repo.resolve(), args.out.resolve())
