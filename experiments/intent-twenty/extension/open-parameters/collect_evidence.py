#!/usr/bin/env python3
"""Package a completed live collection from the six assigned local desks."""
import argparse
import json
from pathlib import Path
import shutil
import sqlite3
from desk import export


ROOT = Path(__file__).resolve().parent

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("desk_directory", type=Path)
    a = p.parse_args()
    allocation = json.loads((ROOT / "freeze" / "allocation.json").read_text())["readers"]
    for lane in sorted(allocation):
        src = (a.desk_directory / lane).resolve()
        if not (src / "desk.sqlite").exists():
            continue
        assert (src / "packet.json").read_bytes() == (ROOT / "freeze" / "packets" / lane / "packet.json").read_bytes()
        dst = ROOT / "evidence" / lane
        dst.mkdir(exist_ok=True)
        shutil.copyfile(src / "desk.sqlite", dst / "desk.sqlite")
        with sqlite3.connect((dst / "desk.sqlite").as_uri() + "?mode=ro&immutable=1", uri=True) as db:
            evidence = export(db)
        (dst / "receipts.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
