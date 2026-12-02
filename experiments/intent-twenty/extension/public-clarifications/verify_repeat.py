#!/usr/bin/env python3
"""Replay the frozen order-sensitivity run and verify choices using upstream facet IDs."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from verify_independent import DIGEST, LETTERS, check, codes, digest, pair_counts, read_json, warrant_counts


def verify(package, dataset, working, original_repeat):
    check(digest(dataset) == DIGEST, "frozen upstream bytes")
    primary = working / "primary"
    repeat = working / "repeat"
    subprocess.run([sys.executable, str(package / "study.py"), str(dataset), str(primary)], check=True)
    subprocess.run([sys.executable, str(package / "repeat.py"), "build", str(primary), str(repeat)], check=True)
    with (package / "freeze.sha256").open() as file:
        primary_manifest = dict(line.strip().split()[::-1] for line in file)
    registration = read_json(package / "repeat-registration.json")
    freeze = read_json(package / "repeat-first-freeze.json")
    primary_freeze = read_json(package / "first-freeze.json")
    check(datetime.fromisoformat(primary_freeze["utc_frozen_before_score"]) <
          datetime.fromisoformat(registration["time_before_any_repeat_assignment"]) <
          datetime.fromisoformat(freeze["utc_frozen_before_repeat_scoring"]), "locally recorded stage sequence")
    check(digest(package / "scores" / "summary.json") == freeze["primary_summary_before_repeat_scoring"], "primary summary hash")
    fresh = {}
    for path in repeat.iterdir():
        fresh["local/repeat-build/" + path.name] = digest(path)
        if original_repeat:
            check(path.read_bytes() == (original_repeat / path.name).read_bytes(), f"repeat staging bytes {path.name}")
    for name in ("REPEAT.md", "repeat.py"):
        fresh["artifact/" + name] = digest(package / name)
    check(fresh == registration["sha256"], "entire repeat input registration")
    published_map = read_json(package / "repeat-map.json")
    check((repeat / "map.json").read_bytes() == (package / "repeat-map.json").read_bytes(), "public/fresh map bytes")
    check((primary / "cases.json").read_bytes() == (package / "cases.json").read_bytes(), "public/primary source metadata bytes")
    check(digest(primary / "cases.json") == primary_manifest["local/build/cases.json"], "frozen primary cases")
    check(digest(package / "support-input.txt") == primary_manifest["artifact/support-input.txt"], "frozen analyst support")
    support = codes(package / "support-input.txt", 2)
    upstream = read_json(dataset)
    by_uid = defaultdict(list)
    for position, uid in upstream["topic_facet_question_id"].items():
        by_uid[uid].append(position)
    metadata = {}
    for topic_order, case in enumerate(read_json(primary / "cases.json")):
        for target_index, target in enumerate(case["targets"]):
            for item in target["observations"]:
                metadata[item["id"]] = case, target, item, topic_order, target_index
    rows, paired, changed = [], defaultdict(dict), []
    block_exposures, seat_exposures = Counter(), Counter()
    seat_order_changes = {}
    all_new, all_old = set(), set()
    for seat in range(4):
        pfile = f"packet-{seat}.json"
        raw_name = f"first-{seat}.txt"
        original = read_json(primary / pfile)
        repeated = read_json(repeat / pfile)
        check(digest(primary / pfile) == primary_manifest["local/build/" + pfile], f"frozen primary seat {seat}")
        for folder, manifest in (("first", primary_freeze), ("repeat-first", freeze)):
            check(digest(package / folder / raw_name) == manifest["raw_sha256"][raw_name], f"frozen panel {folder} seat {seat}")
        initial_codes = codes(package / "first" / raw_name, 3)
        repeat_codes = codes(package / "repeat-first" / raw_name, 3)
        primary_by_id = {e["id"]: e for e in original}
        new_ids = [e["id"] for e in repeated]
        check(list(initial_codes) == list(primary_by_id), "primary raw rows in packet order")
        check(list(repeat_codes) == new_ids == sorted(new_ids), "repeat raw rows in new packet order")
        check(len(initial_codes) == len(repeat_codes) == 16, "16 observations per seat in each panel")
        mapped_sequence = []
        for task in repeated:
            new_id = task["id"]
            key = published_map[new_id]
            old_id = key["original"]
            check(new_id not in all_new and old_id not in all_old, "one-to-one IDs")
            all_new.add(new_id)
            all_old.add(old_id)
            mapped_sequence.append(old_id)
            source = primary_by_id[old_id]
            case, target, item, order, target_index = metadata[old_id]
            topic = case["topic_id"]
            uid = target["source_id"]
            condition = item["condition"]
            check(seat == item["seat"] == key["seat"], "stable reader-seat assignment")
            check(new_id == sha256(("Qulac/Rumbo/reverse/v1/" + old_id).encode()).hexdigest()[:12], "opaque ID remap")
            check({k:v for k,v in task.items() if k not in ("id", "options")} ==
                  {k:v for k,v in source.items() if k not in ("id", "options")}, "verbatim condition, query, question and reply")
            check(list(source["options"]) == list(task["options"]) == list(LETTERS[:len(task["options"])]), "A-onward labels")
            check(list(task["options"].values()) == list(reversed(list(source["options"].values()))), "exact reversed options")
            old_labels = {text: label for label, text in source["options"].items()}
            back = {label: old_labels[text] for label, text in task["options"].items()}
            check(back == key["map"], "option map verified via descriptions")
            # Trace new letters to assigned upstream IDs independently of the letter map.
            facet_ids = case["option_facet_ids"]
            upstream_options = {}
            for facet in facet_ids:
                question_uid = f'{topic}-{facet}-{case["question_id"]}'
                pos, = by_uid[question_uid]
                upstream_options[upstream["facet_desc"][pos]] = upstream["facet_id"][pos]
            new_facets = {label: upstream_options[text] for label, text in task["options"].items()}
            fid = upstream["facet_id"][by_uid[uid][0]]
            old_options = source["options"]
            gold, = [label for label, text in old_options.items() if upstream_options[text] == fid]
            check(gold == target["gold"], "upstream primary gold ID")
            f_new, w_new = repeat_codes[new_id]
            f_old, w_old = initial_codes[old_id]
            check(f_new in back and (w_new in back or w_new == "?"), "valid repeat codes")
            f, w = back[f_new], back.get(w_new, "?")
            check((new_facets[f_new] == fid) == (f == gold), "new facet ID hit agrees with remapped hit")
            check((new_facets.get(w_new) == fid) == (w == gold), "new warranted facet ID hit")
            rivals = target["same_answer_ids"]
            is_mechanical = condition == "W" or len(rivals) > 1
            expected = "?" if is_mechanical else support[target["analyst_id"]][0]
            row = dict(topic_id=topic, source_id=uid, condition=condition, gold=gold, forced=f, warranted=w,
                       original_forced=f_old, original_warranted=w_old, warrant_expected=expected,
                       mechanically_indeterminate=is_mechanical)
            if f != f_old:
                changed.append(dict(source_id=uid, condition=condition, seat=seat, assigned_facet=fid,
                                    primary_forced_code=f_old, repeat_forced_code_mapped=f, repeat_forced_code_raw=f_new,
                                    primary_forced_facet=upstream_options[old_options[f_old]], repeat_forced_facet=new_facets[f_new]))
            rows.append(row)
            check(condition not in paired[uid], "unique condition per target")
            paired[uid][condition] = row
            block_exposures[order // 4, seat, target_index, condition] += 1
            seat_exposures[seat, topic] += 1
        check(set(mapped_sequence) == set(primary_by_id), "complete per-seat bijection")
        count = sum(x != y for x, y in zip(mapped_sequence, primary_by_id))
        check(count > 0, "presentation order changed on every seat")
        seat_order_changes[str(seat)] = count
    check(set(published_map) == all_new and set(metadata) == all_old and not all_new & all_old, "distinct complete ID sets")
    check(len(block_exposures) == len(seat_exposures) == 64 and
          set(block_exposures.values()) == set(seat_exposures.values()) == {1}, "topic and role balance")
    pairs = [(r["R"], r["W"]) for r in paired.values()]
    summary = {"native": pair_counts(pairs, "forced"), "agreement": {}, "committed_wrong_ids": {}}
    wrong_details = []
    for condition in ("R", "W"):
        scoped = [r for r in rows if r["condition"] == condition]
        summary[condition] = warrant_counts(scoped)
        summary["agreement"][condition] = {kind: sum(r[kind] == r["original_" + kind] for r in scoped) for kind in ("forced", "warranted")}
        wrong = [r for r in scoped if r["warranted"] not in ("?", r["gold"])]
        summary["committed_wrong_ids"][condition] = sorted(r["source_id"] for r in wrong)
        wrong_details.extend({k:r[k] for k in ("source_id","condition","gold","warranted","original_warranted","warrant_expected")} for r in wrong)
    check(summary == read_json(package / "repeat-summary.json"), "complete published repeat summary")
    topic_results = {}
    for topic in sorted(set(r["topic_id"] for r in rows)):
        scoped = [pair for pair in pairs if pair[0]["topic_id"] == topic]
        metric = pair_counts(scoped, "forced")
        primary_metric = pair_counts(scoped, "original_forced")
        topic_results[str(topic)] = {k: metric[k] for k in ("retained_hits","withheld_hits","mean_paired_topic_gain")}
        topic_results[str(topic)]["differs_from_primary"] = metric != primary_metric
    return dict(
        checks=dict(registered_digests_verified=len(fresh), all_repeat_ids_match_map=True, complete_reversed_option_sets=64,
                    identical_evidence_excluding_ids_and_options=64, retained_withheld_pairs=len(pairs),
                    upstream_facet_scored_observations=len(rows), reader_topic_cells=len(seat_exposures),
                    balanced_block_reader_role_cells=len(block_exposures), frozen_raw_panels_verified=2,
                    published_repeat_summary_verified=True, local_registration_precedes_local_raw_freeze=True,
                    repeat_build_files_byte_equal_to_staging=5 if original_repeat else None),
        repeat_registration_sha256=digest(package / "repeat-registration.json"), input_sha256=registration["sha256"],
        repeat_raw_sha256=freeze["raw_sha256"], repeat_summary_sha256=digest(package / "repeat-summary.json"),
        rows_changing_position_by_seat=seat_order_changes,
        changed_forced_choices=sorted(changed, key=lambda r:(r["source_id"],r["condition"])),
        changed_warranted_choices=sum(r["warranted"] != r["original_warranted"] for r in rows),
        committed_errors=wrong_details, per_topic=topic_results, repeat_summary=summary, discrepancies=[],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--original-repeat", type=Path)
    parser.add_argument("--out", type=Path)
    a = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        report = verify(Path(__file__).resolve().parent, a.dataset, Path(temporary), a.original_repeat)
    content = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if a.out:
        a.out.write_text(content)
    else:
        sys.stdout.write(content)


if __name__ == "__main__":
    main()
