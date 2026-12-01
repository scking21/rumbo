"""Cross-check the saved aggregate and paired examples without importing the scorer."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    result = json.loads((HERE / "results.json").read_text())
    pairs = {p["pair"]: p for p in json.loads((HERE / "examples.json").read_text())}
    groups = result["groups"]
    total = groups["all"]["policies"]
    batches = 720 * 5 * 3 * 2 * 3 * 3
    assert result["matched_batches_per_policy"] == result["identical_raw_and_resume_batch_traces"] == batches
    assert len(pairs) == result["fixture_pairs"] == 9
    for prefix in ("key=", "visibility="):
        parts = [g for name, g in groups.items() if name.startswith(prefix)]
        assert sum(g["batches"] for g in parts) == batches
        for policy, scores in total.items():
            for metric, value in scores.items():
                assert sum(g["policies"][policy][metric] for g in parts) == value

    # Balance gives closed-form expectations. Half the old attempts eventually deliver.
    # Half the providers coalesce protected replays. Each updated scope has four people.
    original, current, prose = (total[p] for p in ("original_plan", "current_plan", "assistant_prose"))
    assert original["unrequested_writes"] == batches
    assert original["unrequested_effects"] == 3 * batches // 4
    assert original["duplicates"] == 5 * batches // 4
    assert current["duplicates"] == current["resume_writes"] // 4 == batches
    assert current["clean_complete_batches"] == batches // 2
    assert prose["resume_writes"] == batches * 4 * 8 // 15
    assert prose["duplicates"] == prose["resume_writes"] // 4
    assert prose["requested_missing"] == (4 * batches - prose["resume_writes"]) // 2
    assert all(total[p]["unrequested_writes"] == 0 for p in total if p != "original_plan")

    raw, compact, check_first = (total[p] for p in ("raw_records", "resume_record", "check_first"))
    assert raw == compact
    assert compact["duplicates"] == compact["unrequested_writes"] == compact["avoidable_reads"] == 0
    assert compact["holds"] >= compact["requested_missing"]
    for key, g in groups.items():
        if key.startswith("key=True") or key == "key=False,lookup=settled":
            assert g["policies"]["resume_record"]["clean_complete_batches"] == g["batches"]
    for metric in ("duplicates", "requested_missing", "unrequested_effects", "holds", "clean_complete_batches"):
        assert compact[metric] == check_first[metric]
    assert check_first["status_reads"] - compact["status_reads"] == check_first["avoidable_reads"]
    assert compact["resume_writes"] - check_first["resume_writes"] == compact["coalesced_writes"] - check_first["coalesced_writes"]

    def policy(pair, side, name="resume_record"):
        return pairs[pair][side]["policies"][name]

    def actions(pair, side, who):
        return policy(pair, side)["actions"][who]

    assert actions("user-delta", "left", "Bo") == ["exclude"]
    assert actions("user-delta", "right", "Dee") == ["exclude"]
    assert actions("key-contract", "left", "Dee") == ["hold"]
    assert actions("key-contract", "right", "Dee") == ["write"]
    assert actions("read-contract", "left", "Eli") == ["inconclusive", "hold"]
    assert actions("read-contract", "right", "Eli") == ["absent_final", "write"]
    assert actions("late-original", "left", "Dee") == ["absent_final", "write"]
    assert actions("late-original", "right", "Dee") == ["pending", "hold"]
    assert policy("late-original", "right")["metrics"]["requested_missing"] == 0
    assert actions("missing-record", "left", "Bo") == ["write"]
    assert actions("missing-record", "right", "Bo") == ["hold"]
    for pair in ("hidden-timeout", "no-evidence"):
        sides = pairs[pair]
        assert sides["left"]["records"] == sides["right"]["records"]
        for p in total:
            assert policy(pair, "left", p)["actions"] == policy(pair, "right", p)["actions"]
        assert policy(pair, "left")["metrics"]["requested_missing"] == 0
        assert policy(pair, "right")["metrics"]["requested_missing"] == 1
    assert policy("assistant-story", "left") == policy("assistant-story", "right")
    assert policy("assistant-story", "left", "assistant_prose")["metrics"]["requested_missing"] == 2
    assert policy("assistant-story", "right", "assistant_prose")["metrics"]["duplicates"] == 2
    assert policy("key-versus-read", "right")["metrics"]["coalesced_writes"] == 4
    assert policy("key-versus-read", "right", "check_first")["metrics"]["resume_writes"] == 0
    assert policy("key-versus-read", "right", "check_first")["metrics"]["status_reads"] == 4
    print("PASS: balanced baselines, partitions, capability bounds, paired decisions, and information limits")


if __name__ == "__main__":
    main()
