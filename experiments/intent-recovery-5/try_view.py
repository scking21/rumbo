"""Inspect one experimental view using an explicitly supplied local record."""
import argparse
import json
from pathlib import Path

from experiment import RECORD_ARMS, SOURCE_ARMS, render, runtime
from quote_repair.qualifier_repair import render as render_repaired_quote


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("record",type=Path,help="Rumbo v1 JSON record")
    p.add_argument("--arm",required=True,choices=sorted(set(RECORD_ARMS + SOURCE_ARMS + ("quote_repair",))))
    p.add_argument("--question",required=True)
    p.add_argument("--limit",type=int,default=1500)
    p.add_argument("--turns",type=Path,help="authorized JSON array of user/assistant messages, required for source arms")
    args=p.parse_args()
    if not 12<=args.limit<=100000:
        p.error("--limit must be between 12 and 100000")
    source=args.arm in ("capture_source","source_tail","user_tail")
    if source!=bool(args.turns):
        p.error("supply --turns exactly when selecting capture_source, source_tail or user_tail")
    try:
        record=load(args.record)
        if not isinstance(record,dict) or runtime.validate_record(record):
            p.error("invalid Rumbo v1 record")
        turns=load(args.turns) if source else None
        if source and (not isinstance(turns,list) or not all(
                isinstance(t,dict) and t.get("role") in ("user","assistant") and isinstance(t.get("content"),str)
                for t in turns)):
            p.error("--turns requires an array of role/content messages")
        if args.arm == "quote_repair":
            print(render_repaired_quote(record, args.question, args.limit))
        else:
            print(render(args.arm,record,args.question,turns,args.limit))
    except (OSError, ValueError) as exc:
        p.exit(1,f"{exc}\n")


if __name__=="__main__":
    main()
