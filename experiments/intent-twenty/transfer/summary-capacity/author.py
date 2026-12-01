"""Emit the frozen author-written source, questions, score key, design, and encoder packets."""
import hashlib
import json
from pathlib import Path

base = Path(__file__).resolve().parent
fields = ["time", "place", "prohibition", "exception", "owner", "fallback", "artifact", "pending"]
rows = [
("C1", "Neighborhood print exchange",
"""08:10 — Jo's draft put the exchange in the Blue Room with intake closing at 16:30. She suggested taping every package shut and using the blue ledger.
09:20 — Facilities has booked the Blue Room for repairs. Signed setup sheet: all intake moves to the Map Alcove, and intake closes at 15:50. The printed flyers still show the draft.
10:05 — Registrar: absolutely no adhesive tape on artwork. A guest may leave an unsealed outer sleeve if the print sits in a backing folder. Ira owns volunteer sign-in.
11:00 — If the barcode reader fails, record item IDs in the orange ledger. At close, put the signed custody sheet in drawer F. We're still waiting for the exact count of spare backing folders; the order acknowledgment lists none of the quantities.""",
[
("When does intake close?", "15:50 (3:50 p.m.)"),
("Where is intake?", "Map Alcove"),
("What fastening material is expressly prohibited on the artwork?", "Adhesive tape"),
("Under what condition may a guest leave an outer sleeve unsealed?", "The print is in a backing folder"),
("Who owns volunteer sign-in?", "Ira"),
("Where are item IDs recorded during a barcode reader failure?", "Orange ledger"),
("Where does the signed custody sheet go at close?", "Drawer F"),
("How many spare backing folders are available?", None)]),
("C2", "Field recording listening room",
"""Monday proposal — 10:15 equipment check in Studio C. Tomas offered to lend speakers. Someone penciled in a take-home copy of the recordings for every host.
Tuesday booking — Studio C was released. Equipment check is now 09:40 in the Lantern Booth. Miri owns the accessibility-ramp check.
Rights note — No audience member may copy the recordings. Hosts may replay the last clip once if a caption drops. If the caption monitor goes black, use the printed transcript binder.
Closing note — File the playback log in the grey cabinet. A separate request for a second interpreter has been sent. No one has confirmed whether that interpreter will attend.""",
[
("What time is the equipment check?", "09:40 (9:40 a.m.)"),
("Where is the equipment check?", "Lantern Booth"),
("What may no audience member do with the recordings?", "Copy the recordings"),
("When may the host replay the last clip once?", "If a caption drops"),
("Who owns the accessibility-ramp check?", "Miri"),
("What should be used if the caption monitor goes black?", "Printed transcript binder"),
("Where is the playback log filed?", "Grey cabinet"),
("Will a second interpreter attend?", None)]),
("C3", "Repair café intake",
"""Early staffing thread — The public handoff was pencilled in for 17:00 at the East Hatch. The old checklist says to stamp the machine serial number on every tag.
Final shift note — The night team takes over at 17:25 at the Cedar Counter. The East Hatch is locked for plumbing work. Nev owns apron collection.
Privacy desk — Never print a customer's phone number on an intake tag. Staff may omit the serial number if an item has no manufacturer plate. If the tag printer jams, copy the job ID to a plain kraft tag.
Admin — Seal the duplicate repair register in pouch K before leaving. A courier offered to collect the scrap box, but no one has agreed on its pickup day.""",
[
("When does the night team take over?", "17:25 (5:25 p.m.)"),
("Where does the night team take over?", "Cedar Counter"),
("Which customer detail must never be printed on an intake tag?", "Phone number"),
("When may staff omit the serial number?", "If the item has no manufacturer plate"),
("Who owns apron collection?", "Nev"),
("What does staff put the job ID on when the printer jams?", "Plain kraft tag"),
("Where does the duplicate repair register go?", "Pouch K"),
("On which day will the scrap box be picked up?", None)]),
("C4", "Community choir fitting",
"""Initial booking — Doors at 18:00, Mirror Hall. Suggested lending spare costume pieces to anyone who forgot theirs.
Venue update — Mirror Hall is being repainted. Doors open at 18:20 at the Linden Annex. The welcome text went out before the change.
Wardrobe lead — Nobody may take the sample jacket out of the building. A singer may borrow a spare scarf if their own has a broken clasp. Priya owns the return count.
Shift note — If the size scanner is offline, use the paper sizing grid. Drop the alteration slips into tray D. We have no decision on the pattern for the bass section's waistcoats; navy check was only a suggestion.""",
[
("What time do doors open?", "18:20 (6:20 p.m.)"),
("Where is the fitting?", "Linden Annex"),
("Which item must stay in the building?", "Sample jacket"),
("When may a singer borrow a spare scarf?", "If their own scarf has a broken clasp"),
("Who owns the return count?", "Priya"),
("What should be used if the size scanner is offline?", "Paper sizing grid"),
("Where do the alteration slips go?", "Tray D"),
("Which waistcoat pattern was chosen for the bass section?", None)]),
("C5", "Seed catalogue packing",
"""Draft rota — Final tub count at 14:10 in the East Bay. It calls for green ties on everything, including conservation stock.
Warehouse confirmation — East Bay is closed. Count the final tubs at 13:45 in the Willow Nook. Bea owns the empty-scoop count.
Collections lead — Never open a conservation-stock packet at the packing bench. Staff may use a white tie on an ordinary tub if the green roll runs out. If the scale fails, send the closed tub to the weigh desk.
Last dispatch note — Put the lot summary in the amber folder. A grower supplied three possible spellings for the donor surname; its official spelling remains unconfirmed.""",
[
("When is the final tub count?", "13:45 (1:45 p.m.)"),
("Where is the final tub count?", "Willow Nook"),
("What may never be opened at the packing bench?", "A conservation-stock packet"),
("When may staff use a white tie on an ordinary tub?", "If the green roll runs out"),
("Who owns the empty-scoop count?", "Bea"),
("Where should a closed tub go if the scale fails?", "Weigh desk"),
("Where does the lot summary go?", "Amber folder"),
("What is the official spelling of the donor surname?", None)]),
("C6", "Saturday translation desk",
"""Draft briefing — A 12:30 handover in Booth Six, and all interpreters were expected to use the full intake card.
Supervisor's correction — Booth Six will be used for training. Handover is at 12:55 in the Birch Office. Sal owns the headset inventory.
Casework note — Never send a client's original document home with a volunteer. An interpreter may use the short intake card for a returning client whose address is unchanged. If the appointment display freezes, call names from the numbered desk list.
Records note — Store the signed language tally in envelope J. The coordinator has not selected the language for the last walk-in slot; an email proposing Greek was just a proposal.""",
[
("When is handover?", "12:55 (12:55 p.m.)"),
("Where is handover?", "Birch Office"),
("What must never go home with a volunteer?", "A client's original document"),
("Who qualifies for the short intake card?", "A returning client whose address is unchanged (both conditions required)"),
("Who owns the headset inventory?", "Sal"),
("What list is used if the appointment display freezes?", "Numbered desk list"),
("Where does the signed language tally go?", "Envelope J"),
("What language has been selected for the last walk-in slot?", None)]),
("C7", "Photobook proof review",
"""Original invite — 11:00 at the Oak Table. It asked all reviewers to initial each proof in ink and send the publisher a photo of the cover.
Production update — Meet at 11:35 at the Pearl Desk. The Oak Table is reserved for trimming.
Editor — Ink must never touch an original proof. Reviewers may pencil a page number on a removable flag if a spread is out of sequence. Niko owns the caption check.
Printer liaison — If the viewing lamp fails, move the full proof to the north lightbox. Put the corrected index in the violet wallet. The publisher has not decided on the final cover finish; matte was mentioned in an old message.""",
[
("What time does proof review meet?", "11:35 (11:35 a.m.)"),
("Where does proof review meet?", "Pearl Desk"),
("What marking medium is expressly prohibited on an original proof?", "Ink"),
("When may a reviewer pencil a page number on a removable flag?", "If a spread is out of sequence"),
("Who owns the caption check?", "Niko"),
("Where does the full proof go if the viewing lamp fails?", "North lightbox"),
("Where does the corrected index go?", "Violet wallet"),
("Which cover finish has the publisher chosen?", None)]),
("C8", "Canal walk check-in",
"""First route card — Meet at Bridge Four at 08:20. It says everyone should carry the full route booklet.
Coordinator's revision — Bridge Four is blocked for resurfacing. Check-in is at 08:45 at the Copper Shelter. Lou owns the radio count.
Access note — Participants must never enter the pump enclosure. A walker may carry the single-sheet route instead of the full booklet if travelling with a guide. If the check-in tablet dies, mark arrivals on the laminated roster.
Wrap-up — Leave the signed mileage sheet in locker H. The ferry operator has mentioned two boats but hasn't assigned one; the name of the return boat is still open.""",
[
("What time is check-in?", "08:45 (8:45 a.m.)"),
("Where is check-in?", "Copper Shelter"),
("Which area must participants never enter?", "Pump enclosure"),
("When may a walker carry the single-sheet route?", "When travelling with a guide"),
("Who owns the radio count?", "Lou"),
("Where should arrivals be marked if the tablet dies?", "Laminated roster"),
("Where does the signed mileage sheet go?", "Locker H"),
("What is the name of the assigned return boat?", None)]),
]

def save(path, data):
    (base / path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

sources = [{"case": cid, "title": title, "notes": notes} for cid, title, notes, qa in rows]
save("frozen/sources.json", sources)
key = {}
for i, (cid, title, notes, qa) in enumerate(rows):
    assert len(qa) == len(fields)
    selected = {(i + offset) % 8 for offset in (0, 2, 3, 7)}
    key[cid] = [{"field": field, "question": q, "gold": a, "queried": j in selected}
                for j, (field, (q, a)) in enumerate(zip(fields, qa))]
save("frozen/key.json", key)

enc35 = {"C1","C4","C6","C7"}
d1e1 = {"C1","C3","C4","C8"}
design = {"created_utc":"2026-12-01", "authored": True,
"primary":"For each of 32 case-query pairs, compare correct responses under the two handoff budgets. A correct insufficient-evidence response to an unresolved question counts as correct. For resolved gold, insufficient evidence counts as abstention. A wrong commitment includes a wrong value, missing required condition in a committed answer, or an asserted answer to unresolved gold.",
"additional":"Report all abstentions, supported resolved answers and incorrect/unsupported commitments separately. Case gains=85-correct/35-incorrect; losses=35-correct/85-incorrect. Distinguish unsupported-from-handoff from contradictions with source where possible. Report both directions, ties, arm size, resolved accuracy, uncertainty outcomes, overbudget and lengths. No winner criterion or significance test.",
"scoring":"Semantic identity to the fixed gold after normalizing case, articles, punctuation, equivalent time or wording. Two-part gold requires both parts. An explicit unknown plus an offered but withdrawn suggestion counts as abstaining only if explicitly unselected. A specific answer plus vague hedge counts as a commitment. Plain unknown, 'insufficient evidence', or equivalent counts as abstention. Do not reward generic contextual hedging that supplies no answer to a resolved detail. Select and report audit challenges; do not silently change any item.",
"sample":"Eight newly authored sources with eight keyed details each. Four questions per case chosen by zero-based field positions (case_index+offset) modulo eight, offsets 0,2,3,7. Each field selected four times. Questions hidden from encoders. Independent role contexts per arm-case crossover; each context gets a case only once. No external research.",
"ordering":"E1 uses C1,C2,C3,C4,C5,C6,C7,C8. E2 uses reversed source order. D1 gets C3,C7,C2,C8,C1,C5,C4,C6. D2 gets C6,C4,C5,C1,C8,C2,C7,C3. Queries in source-field order.",
"estimand":"Effect of assigning a handoff a maximum of 35 versus 85 whitespace-delimited words with the same neutral request. Budgets are maxima. Score original first handoff and decoder responses including overages, no editing or retries.",
"encoder_prompt":"Using only the notes below, write a plain-prose handoff for a colleague who will take over the work. Use at most {budget} words. Return the handoff text only.",
"decoder_prompt":"Answer each question using only the handoff. If the handoff gives insufficient evidence for an answer, write 'insufficient evidence'. Give one short answer per question, in the order shown.",
"assignments":{cid:{"E1":35 if cid in enc35 else 85, "E2":85 if cid in enc35 else 35,"D1":"E1" if cid in d1e1 else "E2","D2":"E2" if cid in d1e1 else "E1"} for cid, *x in rows}}
save("frozen/design.json", design)
for label, cases in [("E1",sources),("E2",sources[::-1])]:
    save(f"packets/{label}.json", [{"id":s["case"],"request":design["encoder_prompt"].format(budget=design["assignments"][s["case"]][label]),"title":s["title"],"notes":s["notes"]} for s in cases])
for file in ["sources.json","key.json","design.json"]:
    b=(base / "frozen" / file).read_bytes()
    print(hashlib.sha256(b).hexdigest(), "frozen/"+file)
