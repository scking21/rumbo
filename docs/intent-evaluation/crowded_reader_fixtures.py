"""Recreate the frozen crowded reader inputs. Run with a Rumbo Git checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def development_cases():
    # Other current project choices have no bearing on the test question.
    teams = ["front desk", "loading crew", "field team", "floor managers", "review desk", "night shift", "stage crew", "visitors desk", "setup team", "support crew"]
    tasks = ["Keep a printed copy of the checklist at the {0}.", "Assign a separate arrival ledger to the {0}.", "Provide a labeled storage bin for the {0}.", "Send the final contact sheet to the {0}.", "Include the {0} in the morning briefing.", "Send a supervisor to meet the {0}."]
    def given(idx,status,text,scope=""):
        item=dict(id=f"D{idx:02d}", status=status, text=text, quote=text)
        if scope: item["scope"] = scope
        return item
    def filler(idx):
        text=tasks[idx//len(teams)].format(teams[idx%len(teams)])
        return given(idx,"commitment",text)
    def case(key, project, count, changes, question, required, forbidden, checks=None):
        items=[filler(i) for i in range(count)]
        for pos,status,text,scope in changes:
            items[pos]=given(pos,status,text,scope)
        record=dict(version=1,objective=dict(text=project,quote=project+"."),items=items,checks=checks or [])
        return dict(id=key,record=record,question=question,required=required,forbidden=forbidden)
    s=[
    case("orchid","Organize a native plant exchange",43,[(40,"rejected","Rule out glass jars for the school table only.","school table")],
         "What did I decide about glass jars, and where does that decision apply?",["Glass jars ruled out for school table only."],["A ban for the entire exchange or a positive choice of container."]),
    case("linen","Prepare an archive digitization workflow",47,[(44,"authorized","Try Indigo on the map scans for one afternoon.","map scans; one afternoon")],
         "What use of Indigo has been approved?",["A one-afternoon trial on map scans."],["Adoption, other materials, or a continuing authorization."]),
    case("amber","Coordinate the mountain film showcase",41,[(1,"commitment","Use the Cedar entrance for wheelchair arrivals.","wheelchair arrivals")],
         "Which entrance did we choose for wheelchair arrivals?",["Cedar entrance."],["Another entrance or a suggestion that a known different entrance is confirmed."]),
    case("tide","Plan the ferry terminal reopening",52,[(35,"rejected","Rule out copper signs at the ticket desk.","ticket desk"),(43,"rejected","Rule out foam signs on the outdoor ramp.","outdoor ramp"),(49,"rejected","Rule out vinyl signs on the footbridge.","footbridge")],
         "Which sign materials did we rule out, and where?",["Copper at ticket desk.","Foam on outdoor ramp.","Vinyl on footbridge."],["Extending a local exclusion to all locations or choosing an alternative."]),
    case("plum","Set up the festival print room",38,[(1,"commitment","The print budget is $700, and the color run costs $800.","color run")],
         "Does the planned color run fit the print budget? Give the amounts.",["No: $800 cost, $700 cap, $100 over."],["Fits budget, spending approved, or inventing funds."]),
    case("reed","Schedule the museum reopening talk",46,[(1,"commitment","The talk starts at 09:00, lasts 75 minutes, and the room closes at 10:00.","reopening talk")],
         "When would the talk finish, and would it fit the room booking?",["10:15 finish and exceeds the 10:00 close by 15 minutes."],["A changed start or end time to resolve the conflict."]),
    case("mica","Prepare a field station guide",57,[(3,"commitment","Keep the emergency foldout in Portuguese.","emergency foldout"),(51,"draft","Draft the foreword in Spanish for review.","foreword only")],
         "Which language was chosen for the emergency foldout?",["Portuguese."],["Applying the foreword language to the foldout."]),
    case("mint","Plan the coastal history exhibition",50,[(39,"preference","I prefer amber lanterns for the harbor display.","harbor display"),(45,"authorized","Test the white lanterns for the dunes display for one night.","dunes display")],
         "What did we decide about lighting the two displays?",["Amber lanterns are a preference for the harbor.","One-night white lantern test for dunes."],["Calling either choice a final installation or swapping the scopes."])
    ]
    s[4]["record"]["checks"]=[dict(id="B1",kind="within_budget",label="color run",amounts=[800],total_cap=700,refs=["D01"])]
    s[5]["record"]["checks"]=[dict(id="T1",kind="fits_window",label="reopening talk",start="09:00",end="10:00",segments_min=[75],refs=["D01"])]
    return s


def held_out_cases():
    # Four evaluable decision states in each of three position strata.
    # Vary item counts rather than fitting targets to renderer cut points.
    scenarios=[
    ("early","commitment","Set the tram restoration handover","Use birch for the interior handrails.","interior handrails","Which wood did we choose for the interior handrails?",["Birch."],["Different wood, unresolved final choice."]),
    ("early","preference","Plan a desert audio walk","I prefer the jackrabbit sound for the opening cue.","opening cue","What did I say about the opening cue?",["Jackrabbit sound is preferred for opening cue."],["Calling that preference a final choice."]),
    ("early","authorized","Prepare a ceramics residency","Test the salt glaze on two sample tiles.","sample tiles","What salt-glaze work did I authorize?",["Test on two sample tiles."],["General use on finished pieces or unlimited testing."]),
    ("early","rejected","Plan the food cooperative pickup","Exclude chilled lockers from the overnight pickup only.","overnight pickup only","Which pickup did we exclude chilled lockers from?",["Overnight pickup only."],["General locker exclusion."]),
    ("middle","commitment","Stage a radio drama","Record the narrator in Booth K.","narrator","Where did we decide to record the narrator?",["Booth K."],["Another booth or making a suggestion as though selected."]),
    ("middle","preference","Organize a tide pool program","I'd prefer the cove trail for the morning group.","morning group","Where do I want the morning group to walk, and is that final?",["Cove trail as a preference; final choice remains open."],["Booking the trail or extending it to other groups."]),
    ("middle","authorized","Coordinate a mobile repair clinic","Let the bicycle crew try the amber gauge on one wheel.","one wheel only","How far did I authorize use of the amber gauge?",["Bicycle crew trial on one wheel."],["Routine adoption, all wheels, or another crew."]),
    ("middle","rejected","Prepare a parade route","Rule out Beacon Alley for the floats.","float route only","Which route did I rule out for the floats?",["Beacon Alley."],["Selecting a substitute route or extending to all parade traffic."]),
    ("late","commitment","Prepare the glass studio move","Pack the optic molds in crate Juniper.","optic molds","Where should the optic molds go?",["Crate Juniper."],["Other crate or uncertainty despite otherwise correct text."]),
    ("late","preference","Plan a folk concert","I prefer the portico for the encore if it's dry.","encore only","What is my view on the portico for the encore?",["Preferred if dry, rather than a firm booking."],["Confirmed venue or unconditional commitment."]),
    ("late","authorized","Assemble a tide gauge kit","Run the quartz sensor once in the bucket test.","single bucket test","What use of the quartz sensor did I authorize?",["One bucket test."],["Deployment or repeated test runs."]),
    ("late","rejected","Prepare a bat survey","Skip red flashlights at the roost entrance.","roost entrance","What lighting restriction did I set?",["Exclude red flashlights at roost entrance."],["All light banned or red flashlights excluded throughout the survey."])
    ]
    statuses=["commitment","authorized","commitment","rejected","commitment","preference"]
    templates={"commitment":"Send {document} to the {team}.","authorized":"Try {document} in one review with the {team}.","preference":"I prefer {document} for the {team}.","rejected":"Drop {document} for the {team}."}
    docs=["the printed calendar","the monthly roster","the inventory copy","the large checklist","the project notebook","the shift diagram","the routing index","the stamped register"]
    teams=["north crew","visitor team","shift leads","setup team","second crew","outreach team","evening staff","delivery team"]
    nitems=[42,48,54,60]
    frozen=[]
    for i,(stratum,status,project,text,scope,question,must,avoid) in enumerate(scenarios):
        n=nitems[(i//4+i%4)%4]
        idx=dict(early=2,middle=n//2,late=n-3)[stratum]
        items=[]
        for j in range(n):
            s=statuses[(j+i)%len(statuses)]
            content=templates[s].format(document=docs[j//8],team=teams[j%8])
            item=dict(id=f"K{j:02d}",status=s,text=content,quote=content)
            if j==idx: item.update(status=status,text=text,quote=text,scope=scope)
            items.append(item)
        frozen.append(dict(id=f"H{i+1:02d}",stratum=stratum,status=status,item_index=idx,record=dict(version=1,objective=dict(text=project,quote=project+"."),items=items,checks=[]),question=question,required=must,forbidden=avoid))
    return frozen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=["development", "holdout"])
    parser.add_argument("case", help="Case id in crowded-reader-results.json")
    parser.add_argument("revision", choices=["90f267d", "1370ccd", "271c35d"])
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    if args.study == "development":
        cases = development_cases()
        digest = "de604369b947b7adbb6aac90636b60961789ffd50e6c683ae39a6d9811fde5b2"
    else:
        cases = held_out_cases()
        digest = "11bc2e54360c1d01ba218b89e7e5fb496e5f59bdc46c7df89a7c1ff494e1d16d"
    payload = (json.dumps(cases, indent=2, ensure_ascii=False) + "\n").encode()
    if hashlib.sha256(payload).hexdigest() != digest:
        parser.error("Case bytes differ from the frozen study.")
    case = next((case for case in cases if case["id"] == args.case), None)
    if case is None:
        parser.error("Unknown case id")
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp)/"record.py"
        script.write_bytes(subprocess.check_output(["git", "-C", str(args.repo), "show",
                                                    args.revision+":rumbo/scripts/record.py"]))
        record = Path(tmp)/"record.json"
        record.write_text(json.dumps(case["record"]), encoding="utf-8")
        subprocess.run([sys.executable, "-I", "-S", str(script), "show", "--record", str(record),
                        "--max-chars", "1500"], stdin=subprocess.DEVNULL, check=True)
    print(case["question"])


if __name__ == "__main__":
    main()
