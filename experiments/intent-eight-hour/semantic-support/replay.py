"""Rebuild packets, grade joins and summaries from the frozen bank and raw first returns."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

import source_citations
import study


HERE = Path(__file__).resolve().parent


def equal(expected, actual):
    if expected.read_bytes() != actual.read_bytes():
        raise ValueError("replay differs for " + str(expected))


def check_receipts(lane):
    import json
    expected = study.read(HERE / (lane + "-sealed.json"))["files"]
    seen = {}
    for line in (HERE / (lane[:-1] + "-receipts.jsonl")).read_text().splitlines():
        row = json.loads(line)
        path = "returns/" + lane + "/" + row["desk"] + ".json"
        if path in seen:
            raise ValueError("duplicate receipt " + path)
        seen[path] = row["sha256"]
    if seen != expected:
        raise ValueError("first-return receipt differs from closure " + lane)


def replay():
    study.verify_freeze(HERE, "registration.json")
    study.verify_freeze(HERE, "citation-registration.json")
    for manifest in ("packet-freeze.json", "readers-sealed.json", "judge-packet-freeze.json", "judges-sealed.json"):
        study.verify_freeze(HERE, manifest)
    check_receipts("readers")
    check_receipts("judges")
    with TemporaryDirectory(prefix="rumbo-semantic-replay-") as tmp:
        rebuilt = Path(tmp)
        for folder in ("author", "returns"):
            shutil.copytree(HERE / folder, rebuilt / folder)
        study.pack(rebuilt)
        equal(HERE / "packet-freeze.json", rebuilt / "packet-freeze.json")
        for name in ("readers-sealed.json", "judges-sealed.json"):
            shutil.copyfile(HERE / name, rebuilt / name)
        study.judge(rebuilt)
        equal(HERE / "judge-packet-freeze.json", rebuilt / "judge-packet-freeze.json")
        study.score(rebuilt)
        for name in ("scored.json", "comparisons.json", "summary.json", "response-format.json"):
            equal(HERE / name, rebuilt / name)
        if source_citations.audit(rebuilt) != study.read(HERE / "source-citations.json"):
            raise ValueError("secondary source audit differs")
    print("Rebuilt 8 reader packets and 4 judge packets and rescored 96 sealed responses against 192 saved judgments.")


if __name__ == "__main__":
    replay()
