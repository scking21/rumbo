"""Pinned upstream and unchanged candidate functions from the first DiaSumFact study."""
import hashlib
import json

PIN = "fdec07df7ed239360c1f7d4b69f67c5289a335d0"

SOURCE_HASH = "e4b63635483d9e9c6c9474940ad16d09a1f8d0b478ab165dc4380846414eb6b0"

SOURCE_URL = f"https://raw.githubusercontent.com/731935354/Dia-Sum-Fact/{PIN}/annotations.json"

def h(text):
    return hashlib.sha256(text.encode()).hexdigest()

def load_source(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_HASH:
        raise ValueError("Unexpected upstream bytes")
    return json.loads(raw)

def candidates(data):
    unique = {}
    for doc, v in sorted(data.items()):
        turns = v['utterances']
        if v['dataset_name'] != 'SAMSum' or not 4 <= len(turns) <= 30 or sum(len(t.split()) for t in turns) > 550:
            continue
        signature = h(' '.join(' '.join(turns).casefold().split()))
        if signature in unique:
            continue
        rows = [(doc, m, s['index'], s['sentence']) for m, a in v['annotations'].items()
                for s in a['sentence_annotations'] if len(s['sentence'].split()) >= 3]
        if rows:
            unique[signature] = min(rows, key=lambda r:h(f'rumbo-canonical-v1/{doc}/{r[1]}/{r[2]}'))
    return sorted(unique.values(), key=lambda r:h(f'rumbo-draw-v1/{r[0]}/{r[1]}/{r[2]}'))
