"""Create a reference-blind packet with each whole record and work order."""
import json
from pathlib import Path
import sys
src=Path(sys.argv[1])
dest=Path(sys.argv[2])
dest.mkdir()
for p in sorted(src.iterdir()):
    if p.is_dir() and (p/'record.json').is_file():
        packet={'case':p.name,'work_order':(p/'desk.txt').read_text(),'source_record':json.loads((p/'record.json').read_text())}
        (dest/(p.name+'.json')).write_text(json.dumps(packet,ensure_ascii=False,indent=2)+'\n')
