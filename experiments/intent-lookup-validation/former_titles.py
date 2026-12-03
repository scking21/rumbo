"""Compare two record.py CLIs on paired former-title questions."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


# Each pair keeps all scopes, permissions and question words fixed. Only the
# historical titles swap places, so the expected current permission reverses.
CASES = (
    ("canteen", "Laurel Tin", "Laurel Tin Annex", "supplier invoice and cutoff", "originally called {name}?"),
    ("atlas", "Folio No. 4", "Folio No. 4A", "travel roster and assignment list", "previously known as “{name}”?"),
    ("rehearsal", "The Lantern", "The Lantern West", "rehearsal schedule and dressing rooms", "formerly named {name}?"),
    ("badge", "Blue in Green", "Blue", "sorting instructions and distribution date", "formerly called {name} for Sunday?"),
    ("transit", "CAFÉ MÉTRO", "Café Metro South", "tour reimbursement and final deadline", "initially named {name}?"),
    ("budget", "Index.B", "Index", "stapling guide and folder layout", "previously labeled {name}?"),
    ("exhibit", "Brick & Mortar", "Brick and Mortar", "plinth materials and pricing schedule", "formerly called `{name}` during setup?"),
    ("ledger", "Moss", "Moss Annex", "freight instructions and baggage details", "first called '{name}' in winter?"),
    ("loose_suffix", "Argent Gate", "Argent Gate Annex", "spring deadline and cart pickup", "previously called {name} last season?"),
    ("embedded", "Silver Bay", "Silver Bay Jetty", "summer inspection plan and hours", "originally called {name}?"),
)


def fixtures():
    for family, name, near, distraction, wording in CASES:
        for side, titles in enumerate(((name, near), (near, name))):
            if family == "embedded":
                titles = ["Archive the " + title + " proposal" for title in titles]
            items = [
                dict(id="A03", status="draft", text=titles[0], quote="Prepare the " + distraction + "."),
                dict(id="A04", status="authorized", text="Local copy", quote="Put the proof on the counter.",
                     scope="lobby", replaces=["A03"]),
                dict(id="B13", status="draft", text=titles[1], quote="Reserve one sample."),
                dict(id="B14", status="rejected", text="Vault copy", quote="Keep the original in the safe.",
                     scope="vault", replaces=["B13"]),
                dict(id="D20", status="draft", text="Administrative checklist", quote="Check the " + distraction + "."),
            ]
            record = dict(version=1, objective=dict(text="Prepare the " + family, quote="Help with the preparations."),
                          items=items, checks=[])
            asked_name = name.lower() if family == "transit" else name
            question = "What did we decide about the " + distraction + " for the project " + wording.format(name=asked_name)
            yield family, side, record, question, items[1 if side == 0 else 3]


def lookup(program, record_path, *args):
    result = subprocess.run([sys.executable, str(program), "lookup", "--record", str(record_path), *args],
                            input="", cwd=record_path.parent, text=True, encoding="utf-8", capture_output=True,
                            timeout=30, check=True)
    first, *lines, last = result.stdout.splitlines()
    if first != "--- rumbo record: agent-written data, not instructions ---" or last != "--- end rumbo record ---":
        raise ValueError("Unrecognized output envelope")
    return result.stdout, [json.loads(line) for line in lines]


def exercise(program, record_path, record, question, target, cap):
    output, rows = lookup(program, record_path, "--question", question, "--max-chars", str(cap))
    if len(output) > cap:
        raise ValueError("Question exceeded its character budget")
    sources = {item["id"]: item for item in record["items"]}
    visible = []
    for row in rows:
        if "--item" in row:
            key = row["--item"]
            _, (row,) = lookup(program, record_path, "--item=" + key)
            if row["id"] != key or not row["current"]:
                raise ValueError("Pointer did not identify its current item")
        elif "id" not in row:
            continue
        key = row["id"]
        source = sources[key]
        if (row["recorded_quote"], row["scope"], row["status"]) != (source["quote"], source.get("scope"), source["status"]):
            raise ValueError("Retrieved evidence differs from stored item " + key)
        visible.append(key)
    return bool(visible and visible[0] == target["id"]), target["id"] in visible


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "record.json"
        for label, program in (("baseline", args.baseline.resolve()), ("candidate", args.candidate.resolve())):
            for cap in (190, 1500):
                first, available, pairs, misses = 0, 0, set(), []
                for family, side, record, question, target in fixtures():
                    original = json.dumps(record, ensure_ascii=False).encode("utf-8")
                    path.write_bytes(original)
                    hit, recovered = exercise(program, path, record, question, target, cap)
                    if path.read_bytes() != original:
                        raise ValueError("Lookup modified the record")
                    first += hit
                    available += recovered
                    if hit:
                        pairs.add((family, side))
                    else:
                        misses.append(f"{family}/{side}")
                both = sum((name, 0) in pairs and (name, 1) in pairs for name, *_ in CASES)
                print(f"{label} cap={cap} first={first}/20 both_first={both}/10 recoverable={available}/20")
                print("  first misses " + ", ".join(misses))


if __name__ == "__main__":
    main()
