"""Construct the fixed reader experiment. No candidate or model is used to generate inputs."""
import random

# Each row specifies the query, the correct answer, two plausible alternatives,
# the target record (status, scope, paraphrase, recorded wording), and a close distractor.
RECORD_CASES = [
    ("Who has the brass cabinet key for the evening shift?", "Imani keeps it for evenings", "Noor keeps it for evenings", "Imani holds it on every shift",
     "commitment", "evening shift", "Brass cabinet key custodian", "Imani keeps the brass cabinet key on evenings.", "Noor keeps the brass cabinet key on mornings."),
    ("What may go out to subscribers after the June review?", "An internal draft only, no send authorized", "Send the June update immediately", "Send it once the review ends",
     "draft", "subscriber update", "Send June subscriber update after review", "Write a draft for me to review. I will decide separately whether to send anything.", "Send the supplier update after the June review."),
    ("Which entrance do we use when the person arriving cannot take the stairs?", "Cypress for step-free access", "Birch for all arrivals", "Cypress for deliveries only",
     "commitment", "mobility access", "Barrier-free arrivals", "Use the Cypress door for guests needing a level threshold.", "The Birch entrance is for routine check-in."),
    ("For North Pier, which of the two tile finishes did we choose?", "Neither was chosen; Slate was ruled out", "Slate was chosen", "Pearl was chosen",
     "rejected", "North Pier", "North Pier tile finish: Slate", "Rule out Slate at North Pier. I'll decide about Pearl after the sample dries.", "Use Pearl at South Pier."),
    ("Who can approve the orchard invoice if Amara is away?", "Lin may sign only up to £280", "Lin may sign any amount", "Morgan may sign up to £280",
     "authorized", "Amara absent", "Orchard invoice cover", "Lin can sign for the orchard while Amara is away, up to £280.", "Morgan can sign greenhouse invoices up to £280."),
    ("Which catalog are we adopting for the collection?", "No adoption; try Finch for one shelf", "Adopt Finch for the whole collection", "Adopt Wren for the whole collection",
     "authorized", "one shelf", "Adopt Finch catalog", "Try Finch on one shelf first. Choosing a catalog for the collection can wait.", "Staff preferred Wren in the catalog survey."),
    ("¿Dónde recogemos las credenciales del turno de noche?", "At the greenhouse desk", "At the lobby desk", "At either desk",
     "commitment", "night shift", "Night shift credential pickup", "Las credenciales del turno de noche se recogen en el invernadero.", "Las credenciales del turno de día se recogen en el vestíbulo."),
    ("What duration is agreed for the audio walk?", "22 minutes, after the correction", "32 minutes", "22 minutes including setup",
     "commitment", "audio walk itself", "Length of the audio walk", "Change the walk from 32 to 22 minutes. Setup is separate.", "Leave 32 minutes for the curator talk."),
    ("Did we set aside 450 for flowers?", "450 was last year's spend, no allocation agreed", "450 is the approved cap", "450 is the new minimum",
     "exploring", "flowers", "Budget discussion", "450 is what the flowers cost last year. We haven't allocated this year's money.", "450 is approved for the stage cloth."),
    ("What did the owner authorize us to change in the chart?", "Legend wording only", "Legend wording and underlying values", "Chart layout only",
     "authorized", "legend wording only", "Update the chart", "Fix the chart legend wording. Keep the data as supplied.", "Redesign the dashboard layout for the next workshop."),
    ("What if the mountain shuttle is late?", "Hold the opening up to twelve minutes", "Always delay it twelve minutes", "Start at once",
     "commitment", "late mountain shuttle only", "Opening contingency", "If the mountain shuttle is late, hold the opening up to twelve minutes.", "Start the afternoon tour on time even if its shuttle is late."),
    ("What did we decide about printing volunteers' surnames?", "Use initials on public placards", "Use full surnames on public placards", "Use initials everywhere",
     "commitment", "public placards", "Public volunteer identification", "Put initials on public placards. Staff rosters can keep surnames.", "Staff need full surnames on the roster."),
    ("Which screening room can we reserve for the matinée?", "Room K for the matinee only", "Room J for the matinee", "Room K for both screenings",
     "authorized", "matinee only", "Screening reservation", "Reserve Room K for the matinee. We'll choose the evening room later.", "Room J is preferred for the evening screening."),
    ("Which finish should appear in the signed specification?", "Copper is only a mock-up preference", "Specify Copper", "Specify Iron",
     "preference", "mock-up", "Copper finish", "I like Copper for the mock-up. I'm leaving the contract finish undecided.", "The signed lighting specification uses Iron."),
    ("Who gets the first call when a kiln alarm sounds on a weekend?", "Tariq first on weekends", "Jun first on weekends", "Call Tariq and Jun together",
     "commitment", "weekends", "Kiln alarm escalation", "On weekends call Tariq first for the kiln alarm.", "On weekdays call Jun first for the kiln alarm."),
    ("What is the guest's cutoff for delivering the captions?", "Tuesday noon for the guest captions", "Thursday noon for the guest captions", "Tuesday noon for all media",
     "commitment", "guest captions", "Guest materials", "The guest captions are due by noon on Tuesday.", "Thursday noon is the cutoff for speaker photos."),
    ("What have we actually promised the choir about the outdoor set?", "Offer a rehearsal, performance undecided", "Book the performance", "Cancel the performance",
     "authorized", "rehearsal", "Outdoor set", "Offer the choir a rehearsal outside. I still need to decide about the performance.", "Book the orchestra performance outdoors."),
    ("Where should parcels go when the quay floods?", "To Mill House only during flooding", "To Mill House all week", "To the quay store",
     "commitment", "quay flooding", "Weather diversion", "During flooding divert parcels to Mill House; normal routing resumes when the quay reopens.", "Deliver routine parcels to the quay store."),
    ("Which paper weight did I approve for souvenir tickets?", "No weight approved; 170 gsm is a sample", "170 gsm for all souvenir tickets", "120 gsm for souvenir tickets",
     "exploring", "souvenir ticket stock", "Ticket paper sample", "Ask the printer for a 170 gsm sample. I'll choose the ticket stock once I handle it.", "Print wayfinding slips on 120 gsm stock."),
    ("What language should the emergency recording use?", "Korean for emergencies", "English for emergencies", "Korean for all recordings",
     "commitment", "emergency recording", "Emergency voice track", "Record emergency instructions in Korean. Ordinary announcements remain in English.", "Use English for ordinary announcements.")
]

# Conversations deliberately include accurate records, lost assent, lost caveats,
# stale summaries, reference resolution and other-role claims. One target per case.
SOURCE_CASES = [
    ("Has the Elm proof been cleared for the printer?", "Only a private inspection is authorized", "Send the proof", "Discard the proof", "Send the Elm proof to the printer.", [
        ("user","Prepare the Elm proof for my eyes only."),("assistant","I'll tell the printer it is cleared."),("user","No, my review is private. Printing needs a separate decision.")]),
    ("Which of the two stair samples did I select?", "Larch", "Oak", "Neither", "Oak and Larch are available.", [
        ("assistant","The first stair sample is Oak and the second is Larch."),("user","Take the second for the stairs.")]),
    ("Is the lantern purchase approved?", "Approved up to 240 for the school only", "Approved up to 420", "No approval", "The lantern purchase is approved.",[
        ("user","Yes, buy lanterns for the school, up to 240."),("assistant","I have a 420 cap for all sites."),("user","My limit stands.")]),
    ("What did we settle about the Thursday driver?", "Reese is confirmed", "Reese was just suggested", "Amir is confirmed", "Reese is confirmed for Thursday.",[
        ("user","For Thursday we need a driver."),("assistant","Should I put Reese down?"),("user","Yes, confirm Reese for Thursday.")]),
    ("May we publish the mason's interview?", "No public posting yet", "Publish immediately", "Publish only the audio", "Publish the interview.",[
        ("user","In my training example I wrote 'publish the interview'. That was an example."),("assistant","I'll treat it as approval."),("user","There is no public posting decision yet.")]),
    ("Which orchard should receive the spare bench?", "East orchard", "West orchard", "No orchard selected", "Send bench to West orchard.",[
        ("user","Send the spare bench to West orchard."),("assistant","West confirmed."),("user","Correction: the bench belongs in East orchard.")]),
    ("What is the budget for the reserve bell?", "Still undecided", "700", "900", "Reserve bell budget: 700.",[
        ("user","700 was the old quote for the reserve bell."),("assistant","I will use 700 as our spending limit."),("user","No amount is approved for the reserve bell.")]),
    ("What format should the final archive use?", "TIFF", "PNG", "The format is delegated", "Deliver TIFF masters.",[
        ("assistant","I suggest PNG masters."),("user","For the archive, use TIFF masters.")]),
    ("What may the steward change about the dinner list?", "Reorder existing names only", "Add two guests", "Remove absent guests", "Update the dinner list.",[
        ("user","You may reorder the existing names on the dinner list."),("assistant","I'll add two guests as well."),("user","That wasn't part of my instruction.")]),
    ("Did I choose a mirror finish for the fountain?", "No; mirror finish is the designer's proposal", "Choose mirror finish", "Permanently reject mirror finish", "Mirror finish chosen.",[
        ("assistant","I recommend a mirror finish for the fountain."),("user","Put that suggestion in the notes; I'll decide at the site visit.")])
]

TEAMS = ("dispatch","cafeteria","nursery","gallery","theater","print shop","depot","studio")
TASKS = ("Post the shift calendar at", "Collect the delivery receipts from", "Leave one spare clipboard at",
         "Check the sign-in sheet for", "File the weekly inventory at", "List the contact number for",
         "Restock the pencil drawer at", "Keep a counter log for")

def item(i,status,text,quote,scope):
    return dict(id=f"I{i:02d}",status=status,text=text,quote=quote,scope=scope)

def build_cases():
    out = []
    for group,specs in (("record",RECORD_CASES),("source",SOURCE_CASES)):
        for i,spec in enumerate(specs):
            q,correct,a,b=spec[:4]
            rng=random.Random((88201 if group=="record" else 76111)+i)
            size=12 if i%5==0 else 53
            items=[]
            for n in range(size):
                text=f"{TASKS[n//8]} the {TEAMS[n%8]}."
                items.append(item(n,("commitment","authorized","draft","preference")[n%4],text,text,TEAMS[n%8]))
            pos=(1,size//2,size-3,size//3,size*2//3)[i%5]
            if group=="record":
                status,scope,txt,quote,decoy=spec[4:]
                items[pos]=item(pos,status,txt,quote,scope)
                j=(pos+size//2+1)%size
                items[j]=item(j,"commitment",decoy,decoy,"related work")
                turns=None
            else:
                txt,source=spec[4:]
                items[pos]=item(pos,"commitment",txt,txt,"as recorded")
                chatter=[dict(role="user",content=f"{TASKS[n//8]} the {TEAMS[n%8]}. Please keep the details available for tomorrow's handoff.") for n in range(32)]
                k=(0,15,32,11,24)[i%5]
                turns=chatter[:k]+[dict(role=r,content=t) for r,t in source]+chatter[k:]
            choices=[correct,a,b];rng.shuffle(choices)
            rec=dict(version=1,objective=dict(text="Coordinate project handoff",quote="Keep track of the project decisions."),items=items,checks=[])
            out.append(dict(id=group[0]+f"{i+1:02}",group=group,record=rec,question=q,choices=choices,
                            key="ABC"[choices.index(correct)],turns=turns,target=items[pos]["id"]))
    return out
