"""Construct blinded decoder prompts exclusively from captured handoff strings and anonymous menus."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load(path): return json.loads(path.read_text())
def read_response(path, expected_type):
    if not path.exists(): return expected_type()
    try:
        value=load(path)
        return value if isinstance(value,expected_type) else expected_type()
    except (ValueError,TypeError): return expected_type()
def texts():
    handoffs={}
    for d in load(ROOT/'stage1_allocation.json'):
        response=read_response(ROOT/'stage1'/f"{d['desk']}.raw.json",list)
        for i, labels in enumerate(d['packet_order']):
            table=response[i] if i<len(response) and isinstance(response[i],dict) else {}
            for label in labels:
                handoffs[label]=table.get(label) if isinstance(table.get(label),str) else ''
    return handoffs
if __name__=='__main__':
    prefix=[s[2:] for s in (ROOT/'PREREG.md').read_text().splitlines() if s.startswith('> ')][3]
    handoffs=texts()
    for path in sorted((ROOT/'stage2').glob('*.allocation.json')):
        text=prefix+'\n'
        for row in load(path):
            text+='\n'+row['label']+'\nHandoff: '+handoffs[row['source']]+'\nA: '+row['a']+'\nB: '+row['b']+'\n'
        path.with_name(path.name.replace('allocation.json','prompt.txt')).write_text(text)
