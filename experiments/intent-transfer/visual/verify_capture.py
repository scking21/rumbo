"""Check the anonymous records against the nine received packet texts."""
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def main():
    receipts = json.loads((BASE / "receipts.json").read_text())
    observed = [json.loads(line) for line in (BASE / "observations.jsonl").read_text().splitlines()]
    assignments = json.loads((BASE / "assignments.json").read_text())
    readers = sorted({row["reader"] for row in assignments})
    if [row["reader"] for row in receipts] != readers:
        raise ValueError("Received reader IDs differ from the enrolled roster.")
    if [(r["reader"], r["token"]) for r in observed] != [(r["reader"], r["token"]) for r in assignments]:
        raise ValueError("Received requests differ from expected packet order.")
    for receipt in receipts:
        reader = receipt["reader"]
        lines = [receipt["attestation"]]
        lines.extend(
            " | ".join((r["token"], r["answer"], r["reason"]))
            for r in observed if r["reader"] == reader
        )
        reconstructed = ("\n".join(lines) + "\n").encode("utf-8")
        if hashlib.sha256(reconstructed).hexdigest() != receipt["sha256"]:
            raise ValueError(f"Received text mismatch for {reader}.")
    print(f"Verified {len(receipts)} anonymous receipt digests and {len(observed)} assigned decisions.")


if __name__ == "__main__":
    main()
