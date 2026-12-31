"""Remove clocks and session routing IDs from the native journals; preserve action order."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def export(directory, output):
    sessions = json.loads((HERE / "generated/sessions.json").read_text())
    for index, sid in enumerate(sessions, start=1):
        journal = directory / (sid + ".jsonl")
        if not journal.exists():
            continue
        start = None
        for seq, line in enumerate(journal.read_text().splitlines(), start=1):
            event = json.loads(line)
            instant = datetime.fromisoformat(event.pop("time"))
            if start is None:
                start = instant
            delta = instant - start
            elapsed_us = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
            record = dict(reader=f"R{index:02d}", seq=seq, elapsed_us=elapsed_us, **event)
            print(json.dumps(record, ensure_ascii=False, separators=(",", ":")), file=output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journals", type=Path)
    export(parser.parse_args().journals, sys.stdout)
