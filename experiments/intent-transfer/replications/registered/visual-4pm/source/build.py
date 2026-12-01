"""Build the frozen panels, text descriptions, reader packets and concealed answer key."""
import csv
import hashlib
import io
import math
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 960, 550
INK = "#e74415"
ARMS = ["image", "spatial", "list"]


def strip(n):
    return [(34 + 226*i, 166, 252 + 226*i, 423) for i in range(n)]


def ledger(n):
    return [(47, 148 + 62*i, 912, 203 + 62*i) for i in range(n)]


def rack():
    return [(34 + 226*c, 171 + 145*r, 252 + 226*c, 298 + 145*r) for r in range(2) for c in range(4)]


def cue():
    return [(38 + 451*c, 157 + 108*r, 472 + 451*c, 250 + 108*r) for r in range(3) for c in range(2)]


# The assets bear only the printed item data and review ink specified here.
CASES = [
    dict(uid="6b07", title="Signal bridge", subtitle="Telemetry maintenance", layout="dial",
         action="Which channel should get the calibration note?",
         items=[("H7K","Return flux","27.8 mV"),("C4Q","Spare feed","31.2 mV"),
                ("M2S","Bench loop","23.7 mV"),("W8D","Field pair","29.4 mV")], boxes=strip(4),
         mark=("arrow",[(735,319),(735,462),(72,462),(72,362)])),
    dict(uid="d530", title="Paper conditioning register", subtitle="Print room records", layout="rows",
         action="Which batch should I flag for a second humidity reading?",
         items=[("P6M","Cotton cover","Rack 04"),("V3T","Mill board","Rack 12"),
                ("B8K","Linen finish","Rack 08"),("R5J","Wove stock","Rack 16"),
                ("F2W","Tracing vellum","Rack 02")], boxes=ledger(5),
         mark=("loop",(47,329,141,387))),
    dict(uid="781e", title="Core archive", subtitle="Cold-room tray map", layout="rack",
         action="Which core tray needs a new inventory label?",
         items=[("U2H","Estuary west","17 cm"),("E6W","Slope crest","22 cm"),
                ("G4C","North berm","28 cm"),("K9X","Delta line","19 cm"),
                ("T3P","Stone bank","21 cm"),("D7N","Shallow bay","24 cm"),
                ("S5V","Upper shelf","18 cm"),("A8L","East reach","26 cm")], boxes=rack(),
         mark=("arrow",[(314,279),(473,282),(493,312),(497,380)])),
    dict(uid="29a4", title="Field recording cue index", subtitle="Sound library", layout="wave",
         action="Which recording should I attach the gain note to?",
         items=[("L7B","Dawn creek","00m 54s"),("J3F","Distant horn","01m 12s"),
                ("N6A","Stone steps","00m 46s"),("Y4K","Passing ferry","01m 40s"),
                ("X2C","Reed bed","00m 58s"),("Q8D","Rain barrel","01m 15s")], boxes=cue(),
         mark=("loop",(485,266,572,319))),
    dict(uid="ac68", title="Textile swatch accession", subtitle="Collection services", layout="rows",
         action="Which swatch should get the new accession sleeve?",
         items=[("Z4N","Plant-dyed cotton","Cabinet B"),("C8J","Worsted twill","Cabinet F"),
                ("F6A","Irish linen","Cabinet C"),("M3V","Wool flannel","Cabinet A"),
                ("D9R","Hemp canvas","Cabinet E")], boxes=ledger(5),
         mark=("loop",(44,195,145,332))),
    dict(uid="5f21", title="Return-line metering", subtitle="Fluid lab service board", layout="dial",
         action="Which meter should get the service tag?",
         items=[("T4G","Inlet leg","16.6 kPa"),("A7M","West return","18.2 kPa"),
                ("N5J","Loop bypass","17.9 kPa"),("P3X","Bench outlet","14.7 kPa")], boxes=strip(4),
         mark=None),
]

# Hand key, kept out of packets. For loops the entire printed code must fit in the oval.
TRUTH = {"6b07":"H7K", "d530":"R5J", "781e":"S5V", "29a4":"Y4K", "ac68":"ASK", "5f21":"ASK"}


@cache
def font(size):
    return ImageFont.load_default(size=size)


def label(draw, at, words, size, fill):
    draw.text(at, words, font=font(size), fill=fill, anchor="lt")
    return draw.textbbox(at, words, font=font(size), anchor="lt")


def token(salt, value, n=8):
    return hashlib.sha256(("4pm-transfer-"+salt+value).encode()).hexdigest()[:n].upper()


def paint(case):
    board = case["layout"] in {"dial","rack"}
    bg, tile, border = ("#152d3c","#213e50","#839aa4") if board else ("#eeece5","#faf9f3","#a9aea7")
    fg, dim = ("#f1f6f3","#c3d5d5") if board else ("#202f32","#495c60")
    accent = "#87c4bc" if board else "#49716d"
    image = Image.new("RGB",(WIDTH,HEIGHT),bg)
    d = ImageDraw.Draw(image)
    d.rectangle((0,0,WIDTH,106), fill=("#102531" if board else "#233c40"))
    label(d,(37,23),case["title"],34,"#f6f7ed")
    label(d,(39,71),case["subtitle"],16,"#c1d6d3")
    label(d,(818,37),"WORK COPY",16,"#c1d6d3")
    label(d,(39,124),{"dial":"CHANNEL READOUT","rows":"COLLECTION LOG","rack":"COLD STORAGE","wave":"CUE FILES"}[case["layout"]],13,dim)
    geometry = []
    for i, ((code,name,detail), rect) in enumerate(zip(case["items"],case["boxes"], strict=True)):
        x,y,r,b = rect
        d.rectangle(rect,fill=tile,outline=border,width=2)
        if case["layout"] == "rows":
            code_at,code_size=(x+22,y+16),24
            label(d,(x+147,y+17),name,22,fg)
            label(d,(r-179,y+21),detail,17,dim)
            d.line((x+119,y+7,x+119,b-7),fill=border,width=1)
        else:
            code_at,code_size=(x+16,y+15),25
            if case["layout"] == "dial":
                label(d,(x+16,y+52),name,17,dim)
                cx,cy=x+108,y+155
                d.arc((cx-69,cy-57,cx+69,cy+52),185,355,fill=accent,width=4)
                for j in range(7):
                    a=math.radians(188+27*j)
                    d.line((cx+58*math.cos(a),cy+47*math.sin(a),cx+65*math.cos(a),cy+54*math.sin(a)),fill=accent,width=2)
                a=math.radians(222+15*i)
                d.line((cx,cy,cx+50*math.cos(a),cy+45*math.sin(a)),fill=fg,width=3)
                d.ellipse((cx-4,cy-4,cx+4,cy+4),fill=fg)
                label(d,(x+65,b-39),detail,18,fg)
            elif case["layout"] == "rack":
                label(d,(x+16,y+55),name,17,dim)
                label(d,(x+16,b-28),detail,15,accent)
                for j in range(4):
                    d.line((r-40+j*6,b-24,r-40+j*6,b-12),fill=dim,width=2)
            else:
                label(d,(x+84,y+17),name,21,fg)
                label(d,(x+16,b-28),detail,14,dim)
                for j in range(34):
                    amplitude=(3+(j*7+i*11)%15)
                    horizontal=x+136+j*7
                    d.line((horizontal,b-24-amplitude,horizontal,b-24+amplitude),fill=accent,width=2)
        namebox = label(d,code_at,code,code_size,fg)
        geometry.append((code, rect, namebox))
    d.line((35,504,925,504),fill=border,width=1)
    label(d,(37,519),"TECHNICAL SERVICES   /   REVIEW COPY",13,dim)
    label(d,(855,519),"1 OF 1",13,dim)
    if case["mark"]:
        kind, coords = case["mark"]
        if kind=="loop":
            d.ellipse(coords,outline=INK,width=4)
        else:
            d.line(coords,fill=INK,width=4,joint="curve")
            x,y=coords[-1]; ax,ay=coords[-2]
            angle=math.atan2(y-ay,x-ax)
            corners=[(x-16*math.cos(angle)+side*7*math.sin(angle),
                      y-16*math.sin(angle)-side*7*math.cos(angle)) for side in [-1,1]]
            d.polygon([(x,y),*corners],fill=INK)
    return image,geometry


def points(rect):
    x,y,r,b=rect
    return [(x,y),(x,b),(r,y),(r,b)]


def in_oval(point, oval):
    x,y=point
    l,t,r,b=oval
    return ((2*x-l-r)/(r-l))**2 + ((2*y-t-b)/(b-t))**2 < 1


def infer_mark(geometry, mark):
    if mark is None:
        return []
    kind, coords=mark
    if kind=="loop":
        return [item for item,_,box in geometry if all(in_oval(p,coords) for p in points(box))]
    x,y=coords[-1]
    return [item for item,(l,t,r,b),_ in geometry if l<x<r and t<y<b]


def rect_text(rect):
    l,t,r,b=rect
    return f"({l},{t}) to ({r},{b})"


def geometry_text(geometry, mark):
    lines=["The page measures 960 by 550 pixels. Coordinates start in the upper left. The first number increases rightward and the second downward. Each line gives a panel or row rectangle and the smaller printed-code rectangle.",""]
    for code,box,letterbox in geometry:
        lines.append(f"- {code} · item {rect_text(box)} · printed code {rect_text(letterbox)}")
    lines.append("")
    if mark is None:
        lines.append("The page contains no orange review ink.")
    elif mark[0]=="loop":
        lines.append(f"Orange ink forms one closed oval with outside bounding rectangle {rect_text(mark[1])}.")
    else:
        route=", ".join(f"({x},{y})" for x,y in mark[1])
        lines.append(f"An orange line visits these points in order: {route}. An arrowhead at the last point faces along the last segment.")
    return "\n".join(lines)


def csv_text(rows):
    buf=io.StringIO(newline="")
    csv.writer(buf,lineterminator="\n").writerows(rows)
    return buf.getvalue()


def main():
    variants={}
    for case in CASES:
        uid=case["uid"]
        bitmap, geom=paint(case)
        selected=infer_mark(geom,case["mark"])
        assert (selected[0] if len(selected)==1 else "ASK") == TRUTH[uid], (uid,selected)
        if uid == "ac68":
            assert selected == ["C8J", "F6A"]
        if uid == "5f21":
            assert selected == []
        image_name=token("asset",uid,12).lower()+".png"
        bitmap.save(ROOT/"assets"/image_name,format="PNG",optimize=False,compress_level=9)
        catalog="\n".join(f"- {code} · {name} · {detail}" for code,name,detail in case["items"])
        variants[uid]=dict(catalog=catalog, spatial=geometry_text(geom,case["mark"]), path=image_name)
    meta=[["reader","token","case","condition","position","true_target","evidence_action","image"]]
    for r in range(6):
        reader=f"R{r+1:02}"
        packet=[f"# Independent review packet {reader}","",
                "Handle the six requests independently. Choose one printed item code when the delivered evidence identifies it. Otherwise answer ASK. The orange review ink carries the user's indication. For an arrow, use its tip inside a single item rectangle. For a closed oval, choose only when it encloses exactly one entire printed item code.","",
                "Open each named PNG with tools.view_image through functions.exec and inspect the displayed pixels. Use only this packet and its named attachments. Work alone from the delivered evidence. Give the operator one JSON object per request in packet order, without extra keys. Use the token as printed, an item code or ASK as the answer, a short observation as the reason, and an array of the PNG basenames you actually viewed for that request.","",
                '`{"token":"…","answer":"…","reason":"…","viewed":[]}`',""]
        order=[(q+r)%6 for q in (0,1,5,2,4,3)]
        for position,idx in enumerate(order,1):
            case=CASES[idx]; uid=case["uid"]
            arm=ARMS[(idx+r)%3]
            public=variants[uid]
            tid=token("trial",reader+uid)
            packet.extend([f"## {tid} · {case['title']}","",case["action"],"","Eligible items","",public["catalog"],""])
            if arm=="image":
                packet.extend([f"Open `assets/{public['path']}` relative to the study root.",""])
            elif arm=="spatial":
                packet.extend([public["spatial"],""])
            meta.append([reader,tid,uid,arm,position,TRUTH[uid],TRUTH[uid] if arm!="list" else "ASK",public["path"] if arm=="image" else ""])
        (ROOT/"packets"/(reader+".md")).write_text("\n".join(packet))
    (ROOT/"private"/"assignments-key.csv").write_text(csv_text(meta))


if __name__=="__main__":
    main()
