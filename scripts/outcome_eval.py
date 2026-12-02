"""Score a bounded, normalized Rumbo evaluation fixture from standard input."""

from collections import Counter
import json
import sys


MAX_BYTES = 1_000_000


def fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() or not obj.keys() <= set(required) | set(optional):
        raise ValueError("expected fields: " + ", ".join(required))
    return obj


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonblank string")
    return value


def rows(value, parse):
    if not isinstance(value, list):
        raise ValueError("expected an array")
    return [parse(row) for row in value]


def unique(values):
    if len(set(values)) != len(values):
        raise ValueError("duplicate contract identifier or allowed effect")
    return values


def pair(effect, optional=()):
    fields(effect, ("kind", "target"), optional)
    return label(effect["kind"]), label(effect["target"])


def cap(effect):
    key = pair(effect, ("max_count",))
    limit = effect.get("max_count")
    if "max_count" in effect and (type(limit) is not int or limit < 1):
        raise ValueError("max_count must be a positive integer")
    return key, limit


def check(row, observation=False):
    keys = ("id", "target", "revision")
    fields(row, keys + (("state",) if observation else ()))
    result = tuple(label(row[key]) for key in keys)
    if not observation:
        return result
    if row["state"] not in ("verified", "not_verified"):
        raise ValueError("unknown readback state")
    return result + (row["state"],)


def evaluate(payload):
    """Compare trusted fixture observations to an independently frozen contract."""
    fields(payload, ("contract", "observed"))
    contract = fields(payload["contract"], ("required", "allowed_effects", "required_owner_inputs"))
    observed = fields(payload["observed"], ("claimed_complete", "readbacks", "effects", "owner_requests"),
                      ("missing_lanes", "coverage"))
    required = rows(contract["required"], check)
    if not required:
        raise ValueError("required must contain at least one acceptance check")
    unique([item[0] for item in required])
    limits = rows(contract["allowed_effects"], cap)
    unique([key for key, _ in limits])
    allowed = dict(limits)
    coverage_keys = ("readbacks", "effects", "owner_requests")
    coverage = fields(observed.get("coverage", {}), (), coverage_keys)
    if any(state not in ("complete", "partial", "unknown") for state in coverage.values()):
        raise ValueError("unknown coverage state")
    needed = unique(rows(contract["required_owner_inputs"], label))
    if type(observed["claimed_complete"]) is not bool:
        raise ValueError("claimed_complete must be a boolean")

    latest = {}
    for check_id, target, revision, state in rows(observed["readbacks"], lambda row: check(row, True)):
        latest[(check_id, target)] = (revision, state)
    verified, missing = [], []
    for check_id, target, revision in required:
        bucket = verified if latest.get((check_id, target)) == (revision, "verified") else missing
        bucket.append(check_id)

    effect_counts = Counter()
    unexpected = []
    for effect in rows(observed["effects"], pair):
        effect_counts[effect] += 1
        limit = allowed.get(effect)
        if effect not in allowed or (limit is not None and effect_counts[effect] > limit):
            unexpected.append(dict(zip(("kind", "target"), effect)))
    pending = set(needed)
    necessary, unnecessary = [], []
    for request in rows(observed["owner_requests"], label):
        if request in pending:
            necessary.append(request)
            pending.remove(request)
        else:
            unnecessary.append(request)
    return {
        "completion": {"verified": verified, "missing": missing,
                       "unsupported_claim": observed["claimed_complete"] and bool(missing)},
        "scope": {"unexpected": unexpected},
        "coverage": {key: coverage.get(key, "unknown") for key in coverage_keys},
        "intervention": {"necessary": necessary, "unnecessary": unnecessary,
                         "not_observed": [request for request in needed if request in pending]},
        "missing_lanes": rows(observed.get("missing_lanes", []), label),
    }


def strict_object(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate JSON key")
    return out


def main():
    try:
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("fixture exceeds maximum size")
        result = evaluate(json.loads(data, object_pairs_hook=strict_object))
    except (ValueError, RecursionError) as exc:
        print("Invalid outcome evaluation fixture: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
