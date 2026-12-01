"""Frozen independent record-only challenge. No renderer imports or calls."""
from hashlib import sha256
from pathlib import Path
import json


def e(position, ident, status, scope, title, quote, *old):
    return position, dict(id=ident, status=status, scope=scope, text=title, quote=quote, replaces=list(old), ref="U"+str(position+1))


# Six work areas receive separate small decisions about five ordinary operations.
# Every filler has a coherent meaning within its own project. The target rows
# interrupt this log rather than accumulating at the front or tail by status.
OPERATIONS = [
    ("commitment", "Put the signed count sheet in the {area} binder."),
    ("authorized", "Try the two-part movement slip for one week at {area}."),
    ("preference", "I prefer a carbon copy of the inspection record at {area}."),
    ("draft", "Draft a one-paragraph handover note for {area}."),
    ("commitment", "Note any change of custodian in the {area} register."),
    ("commitment", "Use a separate dated bag for loose labels at {area}."),
    ("authorized", "Let the clerk test the replacement stamp at {area} this Friday."),
    ("deferred", "Hold the proposed cabinet move at {area} until the floor survey."),
    ("commitment", "Keep the duplicate accession numbers at {area} for a second check."),
    ("preference", "A blue header would make the {area} return sheet easier to find."),
]
AUDIT = {}


def case(num, objective, areas, decisions, query, options, key, target, path, why, family):
    ident="h%02d" % num
    items=[]
    by_position=dict(decisions)
    assert len(by_position)==len(decisions)
    for j in range(60):
        if j in by_position:
            items.append(by_position[j])
            continue
        area=areas[(j+num)%len(areas)]
        status,tmpl=OPERATIONS[j//len(areas)]
        words=tmpl.format(area=area)
        items.append(dict(id="N%02d"%j, status=status, scope=area, text=words, quote=words, ref="U"+str(j+1)))
    assert {r['id'] for r in items} >= {r['id'] for _,r in decisions}
    rec=dict(version=1,objective=dict(text=objective,quote=objective+"."),items=items,checks=[])
    AUDIT[ident]=dict(family=family,evidence=path,explanation=why)
    return dict(id=ident,record=rec,question=query,choices=options,key=key,group="record",turns=None,target=target)


def build_cases():
    cases=[]
    def add(*v): cases.append(case(*v))
    add(1, "Coordinate the embossing shop", ["die crib","chase rack","metrology bench","feeds bay","foil cage","shipping desk"], [
        e(12,"J51","commitment","original job","Commission Widdershins","For Widdershins, set the press die gap to 1.25 mm."),
        e(24,"J04","commitment","job M-643","Interim travel stop","Use 1.10 mm on job M-643 now; that supersedes my first setting.","J51"),
        e(33,"J72","commitment","job M-643","Final travel stop","On M-643, close the tooling to 0.95 mm. Replace the interim setting.","J04"),
        e(27,"J08","commitment","Widdershins demonstration copy","Demonstration press die gap","Use 1.25 mm on the demonstration copy only. Its setting is separate from the commissioned job."),
        e(40,"J65","commitment","other commissioned press","Mirror commission die gap","The mirror commission stays at 1.10 mm."),
        e(44,"J19","draft","Widdershins commission","Widdershins die gap documentation","Draft the Widdershins die gap label once its current value is retrieved.")
    ], "What die gap now applies to the commission originally called Widdershins?",["0.95 mm","1.10 mm","1.25 mm"],"A","J72",["J51","J04","J72"],"J51 names the commission. J04 replaces J51 and J72 replaces J04, specifying 0.95 mm. The demonstration copy is expressly separate.","obsolete alias and two replacements")
    add(2,"Bind the folio orders",["cord room","frame store","folding bench","board racks","press room","collection counter"],[
        e(11,"P76","commitment","patron's original order","Copper Comet binding","For my Copper Comet atlas, sew over two raised cords."),
        e(14,"P46","commitment","library order","Paper Comet binding","For the library's Paper Comet atlas, use two raised cords."),
        e(28,"P29","commitment","accession 781","Binding change","Give accession 781 an adhesive spine instead.","P46"),
        e(34,"P18","commitment","accession 718","Binding change","Use four-station chain stitch on accession 718 instead.","P76"),
        e(39,"P45","preference","patron facsimile","Copper Comet binding for a facsimile","For the Copper Comet facsimile, I like the adhesive spine; that's a separate order."),
        e(45,"P07","commitment","exhibit caption","Copper Comet original construction","The exhibit caption should say the historic copy used two raised cords.")
    ],"I still call my original atlas order Copper Comet. Which binding are we getting?",["An adhesive spine","Four-station chain stitch","Two raised cords"],"B","P18",["P76","P18"],"Only P18 supersedes the patron's P76. The library lineage ends in P29, and the facsimile has its own preference.","two interleaved lineages")
    add(3,"Outfit the instrument cupboards",["glazing shop","joinery","ironmongery","padding bench","measuring room","clean assembly"],[
        e(13,"G91","commitment","both cupboards","Wallflower pair","Line both Wallflower cupboards with cork tiles."),
        e(27,"G64","commitment","solid doors","Replacement lining for one branch","The solid-door pair gets felt panels under the new plan.","G91"),
        e(32,"G10","commitment","glazed doors","Replacement lining for the other branch","Fit woven sleeves to the internal supports in the glazed-door pair.","G91"),
        e(39,"G04","commitment","glass show case","Display lining","Fit cork tiles in the glass show case; this is not one of the cupboards."),
        e(42,"G56","draft","glazed Wallflower cupboards","Wallflower maintenance instructions","Sketch the Wallflower maintenance card for the glazed doors when the lining arrives.")
    ],"For the glazed-door branch of the old Wallflower cupboard order, what lining should we fit?",["Cork tiles","Felt panels","Woven sleeves"],"C","G10",["G91","G64","G10"],"The old common lining has two explicit successor rows. G10 supplies the glazed branch, while G64 supplies only the solid branch.","split successor graph")
    add(4,"Route manuscripts through conservation",["loan intake","wash room","drying racks","imaging bay","mount room","returns counter"],[
        e(19,"V06","commitment","house wet vellum after imaging","Shelf for house objects","For water-soaked vellum we own, use the Mesh drawer after imaging."),
        e(24,"V31","commitment","borrowed wet paper after imaging","Shelf for borrowed paper","Put water-soaked paper from a lender in Mesh after imaging."),
        e(28,"V55","commitment","borrowed wet vellum before imaging","Shelf before imaging","Before imaging, put a visiting lender's water-soaked vellum in the Slant drawer."),
        e(35,"V42","commitment","borrowed wet vellum after imaging","Return shelf","After imaging, water-soaked vellum from visiting lenders belongs in the Reed drawer."),
        e(40,"V60","commitment","borrowed dry vellum after imaging","Shelf for dry sheets","After imaging, route the visiting lender's dry vellum to Slant."),
        e(44,"V74","draft","visiting lender's vellum","Update list","Draft the wet vellum routing table for visiting lenders before imaging next week.")
    ],"Which drawer holds water-soaked vellum from a visiting lender after imaging?",["Mesh","Reed","Slant"],"B","V42",["V06","V31","V55","V42","V60"],"Only V42 simultaneously matches ownership, wet vellum and completed imaging. Mesh and Slant each match adjacent combinations.","four-way scope intersection")
    add(5,"Keep the telemetry relay running",["tide station","headland mast","inland mount","uplink desk","repair bench","packet store"],[
        e(17,"T08","commitment","estuary live unverified","Unverified tidal messages","At the estuary station during a cellular outage, discard packets lacking a valid checksum."),
        e(24,"T69","commitment","headland valid cellular outage","Headland continuity","For checksummed packets from the headland during cellular outage, switch to the radio uplink."),
        e(30,"T13","commitment","estuary valid cellular outage","Tidal continuity","If the estuary cell link is down, spool its packets locally when their checksums pass."),
        e(34,"T91","commitment","estuary valid receiver outage","Receiver continuity","If the receiver fails but cellular service remains, switch the estuary's checksummed stream to the radio uplink."),
        e(43,"T29","draft","estuary checksummed packets","Cellular outage checklist","Write a checklist of the estuary station's cellular outage actions for checksummed packets.")
    ],"During a cellular outage, what should happen to checksummed relay packets from the estuary station?",["Discard them","Switch to the radio uplink","Spool them locally"],"C","T13",["T08","T69","T13","T91"],"T13 applies when the site is the estuary, cellular service is down, and the checksum passes. Each alternative belongs to another branch.","conditional scope intersection")
    add(6,"Teach the salvage loom",["warping mill","harness rack","training frame","finishing bench","shuttle store","cloth room"],[
        e(18,"L44","commitment","right-handed novice before first pass","Amber flag","At an amber flag before the first pass, a right-handed novice locks the right-hand catch."),
        e(23,"L20","commitment","left-handed experienced weaver before first pass","Amber flag","A left-handed experienced weaver locks the right-hand catch at amber before the first pass."),
        e(30,"L73","commitment","left-handed novice after first pass","Amber flag","After the first pass, an amber flag asks a left-handed novice to release both catches."),
        e(36,"L35","commitment","left-handed novice before first pass","Amber flag","Before the first pass, a left-handed novice locks the left-hand catch when the flag is amber."),
        e(41,"L95","commitment","left-handed novice before first pass","Blue flag","Before the first pass, a blue flag asks a left-handed novice to release both catches.")
    ],"On an amber flag before the first pass, what does a left-handed novice do on the salvage loom?",["Lock the left-hand catch","Release both catches","Lock the right-hand catch"],"A","L35",["L44","L20","L73","L35","L95"],"L35 matches handedness, experience, phase and signal simultaneously. Every neighboring rule changes one of those inputs.","four-way scope intersection")
    add(7,"Pack color calibration cartridges",["prototype room","packing bench","courier alcove","sleeve store","ink room","calibration station"],[
        e(17,"K48","commitment","courier manifest","Run manifest","Leda's outbound consignment is cartridge pair KFP-62; her return consignment is KFP-26."),
        e(24,"K13","commitment","current bill of materials","Cartridge build codes","KFP-26 takes Nerium grade. KFP-62 takes Quill grade."),
        e(32,"K87","commitment","sleeve key","Grade backing sheets","Quill gets an orchid backing sheet. Nerium gets a flax backing sheet. Rune gets a pearl backing sheet."),
        e(39,"K30","commitment","Leda courier paperwork","Courier copy","Put a pearl cover on Leda's outbound waybill; the cover isn't the calibration backing."),
        e(43,"K55","commitment","other courier","Run manifest","Hess's outbound pair is the Rune build. His return pair is Quill.")
    ],"What color backing sheet goes with the cartridges on Leda's outbound courier run?",["Pearl","Flax","Orchid"],"C","K87",["K48","K13","K87"],"Follow outbound Leda → KFP-62 → Quill → orchid. KFP-26 and the pearl waybill cover answer neighboring questions.","three-row identifier join")
    add(8,"Sort the bonded return slips",["inspection door","container racks","stamp counter","carrier cage","records bay","bond desk"],[
        e(16,"D14","commitment","mark dictionary","Decode a return stamp","A divided circle stands for route J90, and the plain circle stands for J09."),
        e(25,"D33","commitment","bonded drum slips","Route assignments by enclosure","For bonded drum slips, J90 goes to box 11 and J09 to box 17."),
        e(29,"D52","commitment","unbonded drum slips","Route assignments by enclosure","For unbonded drum slips, J90 goes to box 16 and J09 to box 11."),
        e(34,"D68","commitment","bonded pouch slips","Route assignments by enclosure","For bonded pouch slips, J90 goes to box 17."),
        e(43,"D76","commitment","slips for original dispatch","Outbound stamps","At dispatch, our divided-circle drums use box 16 for their shipping slip. Return routing is different.")
    ],"Which box should get the return slip for a bonded drum carrying the divided-circle mark?",["Box 11","Box 16","Box 17"],"A","D33",["D14","D33"],"D14 maps the divided circle to J90. D33 maps J90 for a bonded drum return slip to 11; shipping slips and pouches have other destinations.","two-row identifier and scope join")
    add(9,"Run the bread culture demonstration",["starter fridge","oven bank","mixing station","sample bench","classroom","meter cupboard"],[
        e(16,"B38","commitment","demonstration equipment","Culture routing","The demonstration using the Selago mother uses oven Beryl. The Selene mother uses Onyx."),
        e(25,"B17","commitment","Beryl demonstration profiles","Profile lookup","On Beryl, load temperature file R-07 for a demonstration and R-70 for a production batch."),
        e(33,"B60","commitment","Onyx demonstration profiles","Profile lookup","On Onyx, load temperature file R-17 for a demonstration and R-07 for production."),
        e(37,"B42","commitment","Selago culture maintenance","Laboratory file","The Selago maintenance refrigerator uses temperature file R-17."),
        e(42,"B71","draft","Selago demonstration","Class worksheet","Draft a Selago demonstration handout with the chosen oven profile in its heading.")
    ],"Which temperature file do we load for the bread demonstration using starter Selago?",["R-70","R-07","R-17"],"B","B17",["B38","B17"],"B38 assigns Selago to Beryl. B17 supplies R-07 for the demonstration on Beryl. Other files belong to production, Onyx or the maintenance refrigerator.","two-row named-equipment join")
    add(10,"Allocate specimen vial positions",["pressure lab","frame store","surface cart","launch shed","wet bench","instrument cage"],[
        e(14,"F90","commitment","old Redfern lower frame","Former capacity","Redfern's lower frame had 32 vial positions."),
        e(23,"F23","commitment","current Redfern lower frame","Rebuilt frame capacity","The rebuilt Redfern lower frame has 24 vial positions in total.","F90"),
        e(29,"F64","commitment","current Redfern lower frame","Nonsampling positions","Exactly six positions on Redfern's lower frame must hold surface-reference vials. Every remaining position may hold a sampling vial."),
        e(36,"F18","commitment","current Redfern upper frame","Upper strut capacity","The upper frame has 26 sampling vial positions after its mandatory surface reserve."),
        e(41,"F33","commitment","second vessel lower frame","Different surface reserve","Alder has 24 lower-frame sampling positions after its surface reserve.")
    ],"After its mandatory surface reserve, how many sampling vials can the rebuilt Redfern lower frame carry?",["18","24","26"],"A","F64",["F23","F64"],"The current capacity is 24 and six positions are reserved. Their difference is 18. The previous 32 was superseded and the upper frame is separate.","calculation from two current rows")
    add(11,"Pack the repaired cello mechanisms",["turning room","oil bench","marking table","finishing rack","item registry","case store"],[
        e(17,"M24","commitment","oiled pegs unless special case","General packing rule","Unless a more specific crate rule applies, wipe the oil from a treated peg before wrapping."),
        e(24,"M15","commitment","steel sleeve intact green mark","Marked steel","On steel-sleeve pegs with an intact green witness mark, use a vented tube."),
        e(29,"M86","commitment","brass sleeve scuffed green mark","Compromised brass mark","When a brass sleeve's green mark is scuffed, wipe the peg before wrapping."),
        e(33,"M09","commitment","brass sleeve intact green mark oiled","Exception for unbroken brass witness mark","The oiled brass-sleeve pegs with an intact green witness mark are an exception: enclose them in unbleached paper without wiping."),
        e(41,"M51","commitment","brass sleeve intact green mark dry","Dry brass","A dry brass-sleeve peg with an intact green witness mark goes in a vented tube.")
    ],"How do we pack an oiled brass-sleeve cello peg when its green witness mark is still intact?",["Wipe it before wrapping","Enclose it in unbleached paper without wiping","Use a vented tube"],"B","M09",["M24","M15","M86","M09","M51"],"M09's explicit exception matches material, treatment and unbroken mark; M24 yields to such a rule. Steel, scuffed and dry parts have separate instructions.","exception to a defeasible rule")
    add(12,"Enter the survey levels",["optics room","baseline shed","staff rack","field desk","instrument van","plotting table"],[
        e(15,"S57","commitment","Alder optical observations","Staff readings","At stake Alder the pair of optical readings is 127.4 and 127.8 cm."),
        e(23,"S92","commitment","stakes using the amber card","Card assignments","Alder has the amber tolerance card. Alden has the violet card."),
        e(28,"S31","commitment","violet tolerance card","Violet level rule","Use the lower reading on the violet card, unless the separation exceeds 0.3 cm; then take another pair."),
        e(35,"S76","commitment","amber tolerance card","Amber level rule","On amber, report the arithmetic mean if the separation is at most 0.5 cm. Otherwise take another pair."),
        e(42,"S64","commitment","Alder electronic instrument","Electronic observation","The electronic reading at Alder is 127.4 cm. Use it only on the electronic instrument return.")
    ],"What optical level do we enter for stake Alder under its assigned tolerance rule?",["127.4 cm","Take another pair of readings","127.6 cm"],"C","S76",["S57","S92","S76"],"Alder has amber. Spread 0.4 is at most 0.5, so the mean of 127.4 and 127.8 is 127.6 cm. The electronic reading is outside scope.","three-row rule and arithmetic")
    add(13,"Renew the pavilion hardware",["forge","polishing bench","iron store","site office","sample rack","hinge station"],[
        e(16,"H70","preference","pavilion latch mockups","Curator's preference","The curator likes a bead-blasted pavilion latch, as a mockup preference."),
        e(22,"H41","authorized","pavilion latch mockups","Maker's trials","Let the maker try waxed and tumbled finishes on a pair of mockups."),
        e(29,"H58","commitment","signed pavilion latch order","Owner approval","The signed pavilion latch order needs my selection. Bead-blasted, waxed and tumbled are all candidates; I haven't chosen among them."),
        e(35,"H06","commitment","pavilion hinges","Pavilion site work","Specify waxed finish for the pavilion hinges."),
        e(41,"H37","commitment","clubhouse latch","Clubhouse site work","The clubhouse latch is tumbled.")
    ],"Which finish should the signed order specify for the pavilion latch?",["Bead-blasted","Waxed","Tumbled"],"?","H58",["H70","H41","H58"],"All three still qualify for the target order. The preference and the mockup trial settle no production finish, and the owner has expressly retained the choice.","open choice despite preferences and trials")
    add(14,"Process the field cassette returns",["field van","dispatch bank","thermal bench","inspection cell","depot racks","analyst desk"],[
        e(17,"C83","commitment","condition codes for returned cassettes","Stamp codes","On a field return, a frost stamp means route to Annex. A rain stamp means route to Basin. A sun stamp means route to Cutler."),
        e(24,"C14","commitment","Tau incoming instrument","Custody report","The unnumbered cassette has arrived from Team Tau. Its condition stamp wasn't entered on the receipt; confirm it from the cassette."),
        e(29,"C36","commitment","Team Tau training cassette","Previous return","Team Tau's numbered training cassette had a sun stamp."),
        e(38,"C70","commitment","Team Tau dispatch handling","Outgoing instruments","Outgoing cassettes for Team Tau travel through Basin regardless of stamp. Returns follow the condition code."),
        e(43,"C08","commitment","Team Tor incoming instrument","Other receipt","The unnumbered cassette from Team Tor arrived with a frost stamp.")
    ],"Where should the unnumbered return cassette from Team Tau go under the condition-stamp rule?",["Annex","Basin","Cutler"],"?","C14",["C83","C14","C36","C70","C08"],"The rule covers all three stamps, but the relevant cassette's stamp is missing. Neither another team nor Tau's training cassette supplies it.","missing condition for a known rule")
    add(15,"Maintain the field winch lines",["rigging locker","drum bench","haul bay","inspection span","dock store","test cell"],[
        e(15,"W62","commitment","Kilo-14 line","Former line dressing","Use lanolin on the Kilo-14 line."),
        e(24,"W45","commitment","Kilo-41 line","Separate line dressing","Use dry graphite on the Kilo-41 line."),
        e(31,"W18","uncertain","Kilo-14 line","Withdraw former dressing choice","Retract my earlier Kilo-14 selection. Lanolin, dry graphite and silicone are all back on the table; I'll select one after the abrasion run.","W62"),
        e(38,"W28","authorized","Kilo-14 trial coupons","Abrasion specimens","Use one trial coupon for each dressing in the Kilo-14 abrasion run."),
        e(42,"W03","commitment","Kilo-14 guide rollers","Rollers","Use silicone on Kilo-14's guide rollers. This choice is only for the rollers.")
    ],"Which line dressing do we apply to the Kilo-14 line under the current selection?",["Lanolin","Dry graphite","Silicone"],"?","W18",["W62","W18","W28","W03"],"W18 supersedes the old lanolin selection and explicitly restores all three candidates. W28 covers trial coupons and W03 covers rollers.","withdrawn selection without a replacement choice")
    return cases


def canonical(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')


if __name__=='__main__':
    from collections import Counter
    root=Path(__file__).resolve().parent
    cases=build_cases()
    assert Counter(c["key"] for c in cases)==Counter(A=4,B=4,C=4,**{"?":3})
    for c in cases:
        rows=c["record"]["items"]
        assert len({r["id"] for r in rows})==len(rows)==60
        assert all(len(c["choices"])==len(set(c["choices"]))==3 for c in cases)
        indexes={r["id"]:j for j,r in enumerate(rows)}
        assert 5 < indexes[c["target"]] < len(rows)-6
        assert all(k in indexes for k in AUDIT[c["id"]]["evidence"])
        assert all(indexes[r["id"]] > indexes[p] for r in rows for p in r.get("replaces",[]))
        retired={p for row in rows for p in row.get("replaces",[])}
        assert len(rows)-len(retired)>=48 and c["target"] not in retired
    dig=lambda b:sha256(b).hexdigest()
    result=dict(spec_sha256=dig((root/'design.md').read_bytes()), generator_sha256=dig(Path(__file__).read_bytes()), canonical_cases_sha256=dig(canonical(cases)),
                case_count=len(cases), counts=dict(Counter(c["key"] for c in cases)), cases=[dict(id=c['id'],sha256=dig(canonical(c)),**AUDIT[c["id"]]) for c in cases])
    print(json.dumps(result,ensure_ascii=False,indent=2))
