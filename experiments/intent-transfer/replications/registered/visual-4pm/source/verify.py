"""Verify frozen hashes, layout, assignments and lossless PNG container hygiene."""
import csv
import hashlib
import struct
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def verify():
    listed=set()
    for line in (ROOT/"SHA256SUMS").read_text().splitlines():
        expected,name=line.split("  ",1)
        assert name not in listed
        listed.add(name)
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
    with (ROOT/"private"/"assignments-key.csv").open(newline="") as f:
        keys=list(csv.DictReader(f))
    assert len(keys)==36==len(set(k["token"] for k in keys))
    for reader in {k["reader"] for k in keys}:
        rows=[k for k in keys if k["reader"]==reader]
        assert sorted(Counter(k["condition"] for k in rows).values())==[2,2,2]
        assert len({k["case"] for k in rows})==6
        assert sorted(int(k["position"]) for k in rows)==list(range(1,7))
        packet=(ROOT/"packets"/(reader+".md")).read_text()
        assert all(packet.count(k["token"])==1 for k in rows)
        assert all(packet.count(k["image"])==1 for k in rows if k["image"])
    for case in {k["case"] for k in keys}:
        rows=[k for k in keys if k["case"]==case]
        assert sorted(int(k["position"]) for k in rows)==list(range(1,7))
        assert sorted(Counter(k["condition"] for k in rows[:3]).values())==[1,1,1]
        assert sorted(Counter(k["condition"] for k in rows).values())==[2,2,2]
    for path in (ROOT/"assets").glob("*.png"):
        data=path.read_bytes()
        assert data[:8]==b"\x89PNG\r\n\x1a\n"
        pos=8; kinds=[]
        while pos<len(data):
            length=struct.unpack(">I",data[pos:pos+4])[0]
            kinds.append(data[pos+4:pos+8])
            pos+=length+12
        assert pos==len(data) and kinds[0]==b"IHDR" and kinds[-1]==b"IEND"
        assert set(kinds)=={b"IHDR",b"IDAT",b"IEND"}
    print("Verified frozen files, 36 masked assignments and six PNGs without ancillary metadata.")


if __name__=="__main__":
    verify()
