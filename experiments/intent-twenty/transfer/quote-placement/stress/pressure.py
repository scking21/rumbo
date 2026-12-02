"""Apply a fixed cross-workstream background queue identically to every author's fixture."""
import json
from pathlib import Path
import shutil
import sys
from itertools import zip_longest
BACKGROUND = [
("commitment","receiving supplies","Sign for the blue packing-paper cartons at the side entrance.", "Sign for the blue packing-paper cartons when the north depot brings them to the side entrance."),
("preference","staff trays","Keep blank reimbursement slips under the counter in the shallow trays.", "I prefer the shallow counter trays for blank reimbursement slips."),
("authorized","building access","Issue an afternoon arrival pass to the east-door maintenance crew.", "You can issue one afternoon arrival pass to the east-door maintenance crew."),
("deferred","stockroom labels","Hold the stockroom shelf renumbering until the December inventory.", "Put stockroom shelf renumbering aside until the December inventory finishes."),
("rejected","payroll envelopes","Exclude clear-window envelopes from the payroll stationery order.", "Do not order clear-window envelopes for payroll stationery."),
("draft","staff rota","Prepare a provisional two-person evening cover list for the staff room.", "Sketch a two-person evening cover list for the staff room so I can review it tomorrow."),
("commitment","equipment bays","Return the grey charging trolley to equipment bay three after closing.", "After closing, return the grey charging trolley to equipment bay three."),
("exploring","storage fittings","Compare square and round hooks for the utility cupboard fitting trial.", "I am looking at square and round utility cupboard hooks. Bring me both for the fitting trial."),
("preference","delivery labels","Use the small green stickers on crates headed to the west warehouse.", "I prefer small green stickers for crates going to the west warehouse."),
("authorized","staff travel","Book the approved shuttle for the two depot clerks on Friday.", "You may book Friday's approved shuttle for both depot clerks."),
("deferred","facilities surveys","Keep the break-room survey open until the electrician has called in.", "Let the break-room survey wait until we hear back from the electrician."),
("commitment","supplier returns","Attach a return slip to each empty supplier tote before collection.", "Before collection, attach one return slip to every empty supplier tote."),
("uncertain","office clocks","Leave the meeting-room clock mounting method open for maintenance.", "I have not decided whether maintenance should use a hook or bracket for the meeting-room clock."),
("rejected","outdoor storage","Keep the staff parcel locker out of the uncovered rear passage.", "The uncovered rear passage is ruled out as a place for the staff parcel locker."),
("draft","canteen ordering","Prepare a draft of the canteen's Thursday fruit and tea order.", "Draft Thursday's canteen fruit and tea order and leave it in my in-tray."),
("commitment","staff sign-in","Carry a fresh staff sign-in sheet to the upstairs reception desk.", "Take a fresh staff sign-in sheet to upstairs reception before the doors open."),
]
def make(src,dest):
    dest.mkdir()
    extra=[dict(id=f"BG{n:02}",status=s,scope=sc,text=t,quote=q,ref=f"shared-service-note-{n:02}")
           for n,(s,sc,t,q) in enumerate(BACKGROUND,1)]
    for c in sorted(src.iterdir()):
        if not c.is_dir() or not (c/'record.json').exists():
            continue
        folder=dest/c.name;folder.mkdir()
        for n in ['desk.txt','key.json']:
            shutil.copyfile(c/n,folder/n)
        r=json.loads((c/'record.json').read_text())
        assert not {it['id'] for it in r['items']}&{it['id'] for it in extra}
        # Alternating preserves the author's original relative chronology and the background queue.
        r['items']=[it for pair in zip_longest(r['items'],extra) for it in pair if it is not None]
        (folder/'record.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':
    make(Path(sys.argv[1]),Path(sys.argv[2]))
