"""Create reproducible masked packets from public case projections."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = bytes.fromhex('4a1d7e6abbe752c3226c0790dac854f35d776edf9829bcd7f656fdc67e9ba8cf')
DOMAINS = {'topk': 22, 'recurrence': 24}
PUBLIC_FIELDS = {
    'topk': ('request', 'desk_rules', 'slots', 'proposals'),
    'recurrence': ('request', 'window', 'history'),
}
TASK = {
    'topk': 'Apply the request and desk rules to the proposal board. Selection and tie-group IDs are sorted lexicographically. The room capacity is firm.',
    'recurrence': 'Given a request, an inclusive civil-date window, and typed task history, return the ordered list of due dates or ask for clarification. A completion is evidence of when work finished. Only a due event can establish an alternating schedule’s phase.',
}
SCHEMAS = {
    'topk': ['{"action":"select","ids":[<proposal ID>, ...]}', '{"action":"ask_tie","ids":[<proposal ID>, ...]}', '{"action":"report_shortfall","required":<integer>,"available":<integer>}'],
    'recurrence': ['{"action":"list","dates":[<ISO calendar date YYYY-MM-DD in ascending order>, ...]}', '{"action":"clarify"}'],
}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def pretty(obj):
    return (json.dumps(obj, indent=2, sort_keys=False, ensure_ascii=False, allow_nan=False) + '\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def random_key(domain, purpose, case):
    return digest(SEED + b'\0' + domain.encode() + b'\0' + purpose.encode() + b'\0' + canonical(case))


def build(domain, path):
    source = json.loads(path.read_bytes())
    # Keep only public payload fields. Nested proposal identifiers and typed
    # history are part of the task. Top-level reference metadata never enters.
    fields = PUBLIC_FIELDS[domain]
    cases = [{k: row['case'][k] for k in fields} for row in source]
    del source
    assert len(cases) == DOMAINS[domain]
    assert len({canonical(c) for c in cases}) == len(cases)
    assert SCHEMAS[domain]
    order = sorted(enumerate(cases), key=lambda item: random_key(domain, 'allocate', item[1]))
    mapping = []
    packets = {}
    for half, group in zip(('a', 'b'), (order[::2], order[1::2])):
        name = f'{domain}-{half}'
        public = []
        for idx, case in sorted(group, key=lambda item: random_key(domain, 'present', item[1])):
            key = 'Q-' + random_key(domain, 'alias', case)[:12]
            public.append({'key': key, 'case': case})
            mapping.append({'packet': name, 'key': key, 'source_index': idx, 'public_sha256': digest(canonical(case))})
        packets[name] = {
            'task': TASK[domain],
            'return_format': 'Return one JSON array containing exactly one object for each case. Each object has exactly two fields, key (copy its opaque string) and answer (one JSON object in an allowed shape). Use JSON strings for identifiers and dates. Use no prose.',
            'answer_shapes': SCHEMAS[domain],
            'cases': public,
        }
    assert len({m['key'] for m in mapping}) == len(cases)
    return packets, mapping


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--topk', type=Path, default=HERE.parents[1] / 'topk-improvement/sealed/holdout.json')
    arg.add_argument('--recurrence', type=Path, default=HERE.parent / 'recurrence/sealed/holdout.json')
    arg.add_argument('--output', type=Path, default=HERE)
    args = arg.parse_args()
    out = args.output
    (out / 'packets').mkdir(parents=True, exist_ok=True)
    (out / 'private').mkdir(parents=True, exist_ok=True)
    full_mapping = []
    commitments = {}
    sources = {}
    for domain in DOMAINS:
        path = getattr(args, domain)
        sources[domain] = digest(path.read_bytes())
        packets, mapping = build(domain, path)
        full_mapping.extend(mapping)
        for name, packet in packets.items():
            data = pretty(packet)
            (out / 'packets' / (name + '.json')).write_bytes(data)
            commitments[name] = digest(data)
    data = pretty(full_mapping)
    (out / 'private/mapping.json').write_bytes(data)
    (out / 'commitments.json').write_bytes(pretty({'source_sha256': sources, 'packet_sha256': commitments, 'mapping_sha256': digest(data)}))


if __name__ == '__main__':
    main()
