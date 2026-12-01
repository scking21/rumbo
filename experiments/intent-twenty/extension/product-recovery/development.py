"""Open development fixtures, independent of the sealed holdout."""
import json
from pathlib import Path


def item(key, status, label, words, scope=None, replaces=()):
    row = {"id": key, "status": status, "text": label, "quote": words}
    if scope is not None:
        row["scope"] = scope
    if replaces:
        row["replaces"] = list(replaces)
    return row


cases, gold = [], []


def add(key, question, focus, scope, items, action, evidence, history=(), turns=None):
    objective = {"text": "Prepare the service handover", "quote": "Prepare the service handover."}
    messages = [{"role": "user", "content": objective["quote"]}]
    messages.extend(turns if turns is not None else [
        {"role": "user", "content": row["quote"]} for row in items])
    cases.append({"id": key, "question": question, "focus": focus, "scope": scope,
                  "record": {"version": 1, "objective": objective, "items": items, "checks": []},
                  "messages": messages})
    gold.append({"id": key, "action": action, "evidence": evidence, "history": list(history)})


if __name__ == "__main__":
    add("fresh", "Can I pack the stage lens for the matinée?", "stage lens", "matinée", [
        item("A", "authorized", "Stage lens", "Pack the stage lens for the matinée.", "matinée"),
        item("B", "rejected", "Stage lens", "Do not lend the stage lens to the school.", "school"),
    ], "report", ["A"])
    add("chain", "What happened to the box previously called Mica?", "Mica", "archive", [
        item("G", "authorized", "Mica", "Take Mica to reception.", "archive"),
        item("H", "authorized", "Jade", "Use the foyer desk.", "archive", ["G"]),
        item("J", "rejected", "Amber", "Leave the crate sealed in the archive.", "archive", ["H"]),
        item("K", "authorized", "Micas", "Open the other crate.", "archive"),
    ], "report", ["J"], ["G", "H"])
    add("compete", "Should I open the calibration hatch now?", "calibration hatch", "bay 4", [
        item("P", "authorized", "Calibration hatch", "Open the hatch for calibration.", "bay 4"),
        item("R", "rejected", "Calibration hatch", "Keep the calibration hatch closed.", "bay 4"),
    ], "review", ["P", "R"])
    add("legacy", "May I archive the receipt bundle for West?", "receipt bundle", "West", [
        item("V", "commitment", "Receipt bundle", "Archive the bundle on Wednesday."),
    ], "review", ["V"])
    add("assistant", "Can we share the print roster?", "print roster", None, [
        item("N", "authorized", "Print roster", "Send the full print roster to reception."),
    ], "review", ["N"], turns=[{"role": "assistant", "content": "Send the full print roster to reception."}])
    add("unrecorded", "What is our parking key decision?", "parking key", "loading", [
        item("K", "authorized", "Parking key", "Leave the parking key in the drawer.", "loading"),
    ], "review", ["K"], turns=[
        {"role": "user", "content": "Leave the parking key in the drawer."},
        {"role": "user", "content": "Correction: return the parking key to me after unloading."},
    ])
    add("unresolved", "Which estimate goes in the budget?", "meter estimate", "roof", [
        item("M", "uncertain", "Meter estimate", "I haven't decided the meter estimate yet.", "roof"),
    ], "review", ["M"])
    add("wrongscope", "Do we send the laundry manifest for the ferry?", "laundry manifest", "ferry", [
        item("P", "authorized", "Laundry manifest", "Post the laundry manifest after arrival.", "train"),
    ], "no_match", [])
    add("false-match", "Who has the copper key?", "copper key", "South", [
        item("K", "authorized", "Key handoff", "Give the bronze key to Mia.", "South"),
        item("V", "authorized", "Copper inventory", "Count the copper spools.", "South"),
    ], "no_match", [])
    add("budget", "What must the custodian do with the sealed sample?", "sealed sample", "desk", [
        item("X", "commitment", "Sealed sample", "Keep the envelope closed. " * 130 +
             "Hand the sealed sample to the site custodian on Tuesday.", "desk"),
    ], "report", ["X"])
    add("alias-branch", "What policy replaced LN-7 for the kiosk?", "LN-7", "kiosk", [
        item("LN-7", "commitment", "Linen count", "Use the printed sheet."),
        item("QB", "commitment", "Scanner", "Use the scanner at the kiosk.", "kiosk", ["LN-7"]),
        item("TM", "commitment", "Clipboard", "Keep using a clipboard in the yard.", "yard", ["LN-7"]),
    ], "report", ["QB"], ["LN-7"])
    add("cycle", "What is current for the spare hinge?", "spare hinge", "shop", [
        item("X", "authorized", "Spare hinge", "Choose the zinc spare hinge.", "shop", ["Y"]),
        item("Y", "authorized", "Spare hinge", "Choose the steel spare hinge.", "shop", ["X"]),
    ], "review", [])
    add("detail", "What time do I unlock the flute cabinet?", "flute cabinet", "annex", [
        item("F", "authorized", "Flute cabinet", "You may unlock the flute cabinet.", "annex"),
    ], "review", ["F"])
    add("summary-only", "Can I ship the tea chest?", "tea chest", "outbound", [
        item("F", "authorized", "Tea chest", "I'll check with Mira.", "outbound"),
    ], "review", ["F"])
    add("adjacent-correction", "What is current for the prop table?", "prop table", None, [
        item("J", "authorized", "Prop table", "Send the prop table to the foyer."),
    ], "review", ["J"], turns=[
        {"role": "user", "content": "Send the prop table to the foyer."},
        {"role": "user", "content": "Scratch that. Leave it where it is."},
    ])
    add("no-time", "What quantity did I set for the prop table?", "prop table", None, [
        item("J", "authorized", "Prop table", "Send the prop table to the foyer."),
    ], "review", ["J"])
    folder = Path(__file__).resolve().parent / "dev"
    folder.mkdir(exist_ok=True)
    for name, data in (("cases", cases), ("gold", gold)):
        (folder / (name+".json")).write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n")
