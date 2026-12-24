"""Replay seven coordinator-authored choice/execution probes and one diagnostic."""
import argparse
import json
from pathlib import Path
import sys

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readers", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--cases", type=Path, default=Path(__file__).with_name("role-probe.json"))
    args = parser.parse_args()
    sys.path.insert(0, str(args.readers))
    from readers import action_roles, nearest_owner, whole_task
    reports = {}
    for reader in (whole_task, nearest_owner, action_roles):
        rows = []
        for index, (message, choose, execute, signoff) in enumerate(json.loads(args.cases.read_text()), 1):
            got = reader(message)
            rows.append(dict(index=index, predicted=got, scored=index != 3,
                             correct_pair=(got["choose"], got["execute"]) == (choose, execute),
                             signoff_match=got["authorize"] == signoff if signoff else None))
        reports[reader.__name__] = dict(
            correct_pairs=sum(r["correct_pair"] for r in rows if r["scored"]),
            scored_pairs=sum(r["scored"] for r in rows), rows=rows)
    print(json.dumps(reports, indent=2))

if __name__ == "__main__":
    main()
