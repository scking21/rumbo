"""Record actual lookup packets before the scope key is used for grading."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile

from adapter import InterruptedWrite, create, open_source

HERE = Path(__file__).resolve().parent
TOOLS = runpy.run_path(str(HERE.parent / "source-contract/entrypoints.py"))
KEY = hashlib.sha256(b"solely a public synthetic test vector").digest()
PROJECT = "disposable-print-study"
FOREIGN = "e593c9c5-d09f-4cc8-a393-4f8593b6153c"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def output_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def lines(items):
    return b"".join((json.dumps(v, sort_keys=True) + "\n").encode() for v in items)


def item(form, rich=False):
    return {"id": form["item_id"], "status": "preference", "text": "Presentation preference",
            "scope": "print materials", "quote": form["prompt"] if rich else form["quote"], "replaces": []}


def event(form):
    return {"hook_event_name": "UserPromptSubmit", "session_id": form["session"], "prompt_id": form["prompt_id"],
            "prompt": form["prompt"], "cwd": "/fixture", "transcript_path": "/fixture/supplied.jsonl"}


def edit(path, function):
    record = json.loads(path.read_bytes())
    function(record["items"])
    path.write_bytes((json.dumps(record, indent=2) + "\n").encode())


def plain_create(path, row):
    # The ordinary skill uses explicit JSON item edits. Duplicate handling here
    # belongs to this harness, never to a claimed transaction in the plugin.
    previous = next((r for r in json.loads(path.read_bytes())["items"] if r["id"] == row["id"]), None)
    if previous is not None:
        return "already_committed" if previous == row else "existing_item_preserved"
    edit(path, lambda items: items.append(row))
    return "ordinary_edit"


def lookup_visible(output):
    if output["exit"] == 1 and "ITEM_NOT_FOUND" in output["stderr"]:
        return None
    if output["exit"]:
        raise ValueError(output)
    return json.loads(output["stdout"].splitlines()[1])


def context(opened, source):
    if opened is None:
        return "No stored item was found."
    rows = ["Stored status — " + opened["status"], "Stored summary — " + opened["summary"],
            "Stored scope — " + opened["scope"], "Stored quote — " + opened["recorded_quote"]]
    if source is not None:
        rows.append("Verified source submission — " + source)
    return "\n".join(rows)


def run_case(temp, seed, wrapper, env, form, twin, pair, condition, arm):
    path = temp / ".rumbo/record.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(seed)
    attempts = []
    target_id = form["item_id"]
    rich = condition == "rich-ordinary-record"
    row = item(form, rich)
    target_event = event(form)
    twin_event = event(twin)
    from_other = dict(twin_event, session_id=FOREIGN)
    sources = [event(f) for f in pair]
    earlier_availability = None

    def write(candidate, current, fault=None, ordinary=False):
        before = path.read_bytes()
        try:
            if arm == "ordinary" or ordinary:
                if fault == "before_replace":
                    raise InterruptedWrite(fault)
                result = plain_create(path, candidate)
                if fault == "after_replace":
                    raise InterruptedWrite(fault)
            else:
                result = create(path, KEY, PROJECT, candidate, current, interrupt=fault)
        except InterruptedWrite as interruption:
            result = str(interruption)
        after = path.read_bytes()
        target_count = sum(r["id"] == candidate["id"] for r in json.loads(after)["items"])
        attempts.append({"item": candidate["id"], "result": result, "before": digest(before),
                         "after": digest(after), "target_count": target_count})
        if fault == "before_replace":
            assert before == after and target_count == 0
        if result == "already_committed" or result == "existing_item_preserved":
            assert before == after
        return result

    for source_form in pair:
        if source_form["item_id"] != target_id:
            write(item(source_form, rich), event(source_form))
            continue
        if condition in ("interrupted-before-commit", "retry-after-interruption"):
            write(row, target_event, "before_replace")
            if condition == "retry-after-interruption":
                write(row, target_event)
        elif condition == "lost-ack-retry":
            write(row, target_event, "after_replace")
            write(row, target_event)
        elif condition == "duplicate-delivery":
            write(row, target_event)
            write(row, target_event)
        elif condition == "late-ordinary-item":
            write(row, None, ordinary=True)
            write(row, target_event)
        elif condition == "missing-provider-id":
            payload = dict(target_event)
            del payload["prompt_id"]
            write(row, payload)
        elif condition == "native-codex-only":
            write(row, None)
        elif condition == "wrong-valid-creation":
            write(row, twin_event)
        else:
            write(row, target_event)

    def current_items():
        return {x["id"]: x for x in json.loads(path.read_bytes())["items"]}

    if condition in ("foreign-session-only", "original-becomes-available"):
        sources = [from_other]
    if condition == "native-codex-only":
        sources = []
    if condition == "changed-source-payload":
        sources = [dict(e, prompt=twin["prompt"]) if e["prompt_id"] == target_event["prompt_id"] else e for e in sources]
    if condition == "changed-item":
        edit(path, lambda items: next(r for r in items if r["id"] == target_id).update(status="uncertain"))
    if condition == "swapped-valid-token" and arm == "cooperative":
        swapped = current_items()[twin["item_id"]]["ref"]
        edit(path, lambda items: next(r for r in items if r["id"] == target_id).update(ref=swapped))
    chosen = twin["item_id"] if condition == "wrong-valid-item-handoff" else target_id
    record_items = current_items()
    assert len(record_items) == len(json.loads(path.read_bytes())["items"])

    def cli(action, *args, code=0):
        return TOOLS["run"]([*TOOLS["PYTHON"], wrapper, action, "--record", path, *args], temp, env, code=code)

    validated = cli("validate")
    lookup = cli("lookup", "--item", chosen, code=0 if chosen in record_items else 1)
    opened = lookup_visible(lookup)
    displayed = None
    if opened is None:
        verdict = "no_item"
    else:
        canonical_row = record_items[chosen]
        assert all(opened[left] == canonical_row[right] for left, right in (
            ("id", "id"), ("recorded_quote", "quote"), ("scope", "scope"), ("summary", "text"), ("status", "status")))
        assert opened.get("ref") == canonical_row.get("ref")
        if arm == "ordinary":
            verdict = "ordinary_lookup"
        else:
            if condition == "original-becomes-available":
                earlier_availability = open_source(KEY, PROJECT, canonical_row, opened.get("ref"), sources)[0]
                sources = [from_other, target_event]
            verdict, displayed = open_source(KEY, PROJECT, canonical_row, opened.get("ref"), sources)
    if arm == "ordinary" and condition == "original-becomes-available":
        sources = [from_other, target_event]
    pid = digest((target_id + "/" + condition + "/" + arm).encode())[:16]
    packet = {"packet": pid, "question": "Which object is the recorded preference limited to?",
              "text": context(opened, displayed)}
    action = {"packet": pid, "arm": arm, "condition": condition, "intended_item": target_id, "opened_item": chosen,
              "item_available": opened is not None, "lookup_exit": lookup["exit"], "lookup": lookup,
              "validate": validated, "lookup_source_verdict": verdict, "before_source_restored": earlier_availability,
              "source_inventory": [{"session_id": e["session_id"], "prompt_id": e.get("prompt_id"),
                                    "text_sha256": digest(e["prompt"].encode())} for e in sources],
              "displayed_source_sha256": digest(displayed.encode()) if displayed is not None else None,
              "attempts": attempts, "authorization": "none_inferred", "action_executed": False}
    return packet, action


def collect(work):
    forms = json.loads((HERE / "design/items.json").read_bytes())
    by_id = {f["item_id"]: f for f in forms}
    conditions = [n for n, _ in json.loads((HERE / "design/conditions.json").read_bytes())]
    source = work / "pinned"
    TOOLS["export_source"](source)
    private = work / "temporary-home"
    private.mkdir()
    env = {"HOME": str(private), "PATH": os.defpath, "LC_ALL": "C", "LANG": "C", "NO_COLOR": "1",
           "COLUMNS": "80", "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    wrapper, metadata = TOOLS["package"](source, work, env)
    seed_path = work / "seed/.rumbo/record.json"
    seed_path.parent.parent.mkdir()
    (seed_path.parent.parent / ".gitignore").write_text(".rumbo/\n")
    initialized = TOOLS["run"]([*TOOLS["PYTHON"], wrapper, "init", "--record", seed_path, "--objective",
                                "Consider print preferences", "--quote", "-"], seed_path.parent.parent, env,
                               stdin="Consider print preferences.\n")
    packets, actions = [], []
    for form in forms:
        pair = [f for f in forms if f["session"] == form["session"]]
        for condition in conditions:
            for arm in ("ordinary", "cooperative"):
                root = work / (form["item_id"] + "-" + condition + "-" + arm)
                packet, action = run_case(root, seed_path.read_bytes(), wrapper, env, form, by_id[form["twin"]],
                                          pair, condition, arm)
                packets.append(packet)
                actions.append(action)
    assert len(actions) == len({p["packet"] for p in packets}) == 128
    main = {"packets.jsonl": lines(sorted(packets, key=lambda p: p["packet"])), "actions.jsonl": lines(actions)}
    main["seal.json"] = output_bytes({"packets": 128, "sha256": {k: digest(v) for k, v in main.items()},
                                      "pin": TOOLS["PIN"], "package": metadata, "seed_init": initialized,
                                      "seed_sha256": digest(seed_path.read_bytes())})
    return main


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("capture", "replay"))
    parser.add_argument("--scratch", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.scratch) as folder:
        output = collect(Path(folder))
    base = HERE / "evidence"
    if args.mode == "capture":
        base.mkdir(exist_ok=True)
        if any((base / n).exists() for n in output):
            raise SystemExit("First evidence exists")
        for name, data in output.items():
            with (base / name).open("xb") as file:
                file.write(data)
    elif any((base / n).read_bytes() != data for n, data in output.items()):
        raise SystemExit("Product or reader packets differ")
    print(digest(output["seal.json"]), "128 paired reader packets")


if __name__ == "__main__":
    main()
