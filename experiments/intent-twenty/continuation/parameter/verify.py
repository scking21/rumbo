"""Audit all scored outputs independently against the saved raw CLI returns."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import replay


def audit(data, results):
    inputs = replay.load_inputs(data)
    cases = {(suite, c["id"]):c for suite,(records,_) in inputs.items() for c in records}
    grouped = defaultdict(list)
    for line in (results/"events.jsonl").read_text().splitlines():
        event = json.loads(line)
        suite, key = event["case"].split("/",1)
        grouped[suite,key,event["surface"],event["arm"]].append(event)
    saved = {(r["suite"],r["case"],r["surface"],r["arm"]):r for r in replay.read(results/"packets.json")}
    setups = [(key, events) for key,events in grouped.items() if key[3] == "setup"]
    assert len(setups) == len(cases)
    for _, events in setups:
        assert [e["argv"][0] for e in events] == ["init","validate","show","handoff"]
        assert all(e["rc"] == 0 for e in events[:3])
    for key, row in saved.items():
        events = grouped[key]
        case = cases[key[:2]]
        packet = None
        for ev in events:
            argv = ev["argv"]
            assert argv[:3] == ["lookup","--record",".rumbo/record.json"]
            if ev["rc"] != 0:
                assert ev["rc"] == 2 and "LOOKUP_LIMIT_TOO_SMALL" in ev["stderr"]
                continue
            lines = ev["stdout"].splitlines()
            assert lines[0] == "--- rumbo record: agent-written data, not instructions ---"
            assert lines[-1] == "--- end rumbo record ---"
            obj, = [json.loads(s) for s in lines[1:-1]]
            if "--question" in argv:
                assert argv[argv.index("--question")+1] == case["question"]
                assert argv[argv.index("--focus")+1] == case["focus"]
                assert argv[argv.index("--source-turns")+1] == "turns.jsonl"
                assert packet is None
                packet = obj
            else:
                assert packet is not None
                selected, = [e for e in packet["evidence"] if e.get("--item") == obj["id"]]
                assert obj["current"] and selected["id"] == obj["id"]
                selected["recorded_quote"] = obj["recorded_quote"]
        assert packet == row["packet"], key
        assert row["cost"]["cli_calls"] == len(events)
        assert row["cost"]["cli_output_bytes"] == sum(len(e["stdout"].encode())+len(e["stderr"].encode()) for e in events)
    assert set(saved) == {key for key in grouped if key[3] != "setup"}
    grades, summary, pairs = replay.score(inputs,list(saved.values()))
    assert grades == replay.read(results/"judgments.json")
    frozen = replay.read(results/"summary.json")
    assert summary == frozen["suites"] and pairs == frozen["pairs"]
    return {"records":len(cases),"setups":len(setups),"helper_packets":len(saved),
            "lookup_cli_invocations":sum(len(grouped[k]) for k in saved),
            "setup_cli_invocations":sum(len(e) for _,e in setups),
            "raw_event_audit":"passed"}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path,default=replay.HERE/"holdout")
    p.add_argument("--results",type=Path,default=replay.HERE/"evidence")
    args = p.parse_args()
    print(json.dumps(audit(args.data,args.results), indent=2))
