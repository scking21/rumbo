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
        records[key].setdefault(kind, []).append(order)

    counts = dict(questions=0, resolutions=0, automated_responses=0, operator_responses=0,
                  aborted_without_observed_response=0, unresolved_provenance=0)
    for row in records.values():
        if "request" not in row:
            counts["unresolved_provenance"] += 1
            continue
        counts["questions"] += 1
        opened = row["request"][0]
        resolved = next((order for order in row.get("resolved", ()) if order > opened), None)
        aborted = next((order for order in row.get("aborted", ()) if order > opened), None)
        if resolved is not None:
            counts["resolutions"] += 1
        terminal = min((x for x in (resolved, aborted) if x is not None), default=float("inf"))
        responses = [kind for kind in ("operator_response", "automated_response")
                     if any(opened < order < terminal for order in row.get(kind, ()))]
        if len(responses) == 1:
            counts[responses[0] + "s"] += 1
        elif not responses and aborted is not None:
            counts["aborted_without_observed_response"] += 1
        else:
            counts["unresolved_provenance"] += 1
    return {"capture_scope": payload["capture_scope"], "observed": counts}


def _strict_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON field")
        obj[key] = value
    return obj


def main():
    try:
        data = sys.stdin.buffer.read(_LIMIT + 1)
        if len(data) > _LIMIT:
            raise ValueError("input exceeds one megabyte")
        print(json.dumps(evaluate(json.loads(data, object_pairs_hook=_strict_object)), sort_keys=True))
    except (ValueError, UnicodeError, RecursionError) as error:
        print(f"codex receipt evaluation: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
