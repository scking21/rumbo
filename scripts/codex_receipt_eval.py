"""Score privacy-safe, host-normalized Codex App Server receipt observations."""
from collections import defaultdict
import json
import sys

_LIMIT = 1_000_000
_KINDS = {"request", "resolved", "automated_response", "operator_response", "aborted"}


def _valid_key(value):
    return (type(value) is int and 0 <= value < 2**53) or (
        isinstance(value, str) and 0 < len(value) <= 120 and value == value.strip()
    )


def evaluate(payload):
    """Retain distinct questions, responses and resolutions, never infer a person."""
    if not isinstance(payload, dict) or set(payload) != {"capture_scope", "observations"}:
        raise ValueError("expected capture_scope and observations")
    if payload["capture_scope"] not in ("isolated_both_directions", "partial"):
        raise ValueError("unknown capture_scope")
    if not isinstance(payload["observations"], list):
        raise ValueError("expected an observation array")
    records = defaultdict(dict)
    for order, event in enumerate(payload["observations"]):
        if not isinstance(event, dict) or set(event) != {
            "generation", "connection", "thread", "request", "kind"
        }:
            raise ValueError("invalid observation fields")
        if not all(_valid_key(event[k]) for k in ("generation", "connection", "thread", "request")):
            raise ValueError("invalid scope or request identifier")
        kind = event["kind"]
        if not isinstance(kind, str) or kind not in _KINDS:
            raise ValueError("unknown observation kind")
        key = tuple(event[k] for k in ("generation", "connection", "thread", "request"))
        records[key].setdefault(kind, order)

    counts = dict(questions=0, resolutions=0, automated_responses=0, operator_responses=0,
                  aborted_without_observed_response=0, unresolved_provenance=0)
    for row in records.values():
        if "request" not in row:
            counts["unresolved_provenance"] += 1
            continue
        counts["questions"] += 1
        if "resolved" in row and row["resolved"] > row["request"]:
            counts["resolutions"] += 1
        terminal = min((row[k] for k in ("resolved", "aborted") if k in row), default=float("inf"))
        responses = [k for k in ("operator_response", "automated_response") if k in row]
        if len(responses) == 1 and row["request"] < row[responses[0]] < terminal:
            counts[responses[0] + "s"] += 1
        elif not responses and "aborted" in row and row["aborted"] > row["request"]:
            counts["aborted_without_observed_response"] += 1
        else:
            counts["unresolved_provenance"] += 1
    return {"capture_scope": payload["capture_scope"], "observed": counts}


def main():
    try:
        data = sys.stdin.buffer.read(_LIMIT + 1)
        if len(data) > _LIMIT:
            raise ValueError("input exceeds one megabyte")
        print(json.dumps(evaluate(json.loads(data)), sort_keys=True))
    except (ValueError, UnicodeError, RecursionError) as error:
        print(f"codex receipt evaluation: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
