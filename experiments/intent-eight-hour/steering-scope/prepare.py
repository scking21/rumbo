"""Build identical case inputs and interface-specific desks without reading gold in packet construction."""
import argparse
import hashlib
import json
from pathlib import Path
from state import BUDGET, compact, validated

HERE = Path(__file__).resolve().parent
GROUPS = ("time", "addition", "pause", "transfer")


def dump(v):
    return (json.dumps(v, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def emit(path, data, mode):
    if mode == "replay":
        if path.read_bytes() != data:
            raise SystemExit("Differs: " + path.name)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)


def gather():
    bank = []
    keys = []
    for prefix in ("H", "J"):
        bank += json.loads((HERE / f"authors/{prefix}-public.json").read_bytes())
        keys += json.loads((HERE / f"authors/{prefix}-key.json").read_bytes())
    return bank, {k["base"]: k for k in keys}


def allocate(bank):
    packet = {}
    labels = {}
    for a, prefix in enumerate(("H", "J")):
        for f, family in enumerate(GROUPS):
            matches = [p for p in bank if p["base"].startswith(prefix) and p["family"] == family]
            assert len(matches) == 1
            p = matches[0]
            initial = validated(p["plan"], p["catalog"], p["owners"])
            assert len(p["updates"]) == 2
            for v, update in enumerate(p["updates"]):
                k = sha(("steering-scope/held-out/" + p["base"] + "/" + str(v)).encode())[:12]
                labels[k] = {"base": p["base"], "variant": v}
                shared = {"case": k, "setting": p["setting"], "catalog": p["catalog"], "owners": p["owners"],
                          "plan": initial, "update": update}
                for arm in ("full", "patch"):
                    desk = arm + "-" + str((2*a + v + f) % 4 + 1)
                    packet.setdefault(desk, []).append(shared)
    assert len(labels) == 16 and len(packet) == 8
    return labels, packet


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("capture", "replay"))
    args = ap.parse_args()
    bank, keys = gather()
    labels, packets = allocate(bank)
    by_base = {p["base"]: p for p in bank}
    validation = {}
    for k, ref in labels.items():
        p = by_base[ref["base"]]
        expected = keys[p["base"]]["expected"][ref["variant"]]["plan"]
        try:
            target = validated(expected, p["catalog"], p["owners"])
            result = {"key_valid": True, "full_key_bytes": len(compact(target)), "fits_budget": len(compact(target)) <= BUDGET}
        except (ValueError, TypeError, KeyError) as err:
            result = {"key_valid": False, "reason": str(err)}
        validation[k] = result
    brief = (HERE / "design/editor-brief.md").read_text()
    common, modes = brief.split("Full-plan interface:", 1)
    full, patch = modes.split("Scoped-edit interface:", 1)
    outputs = {"design/assignment.json": dump(labels), "design/validation.json": dump(validation)}
    for desk, cases in packets.items():
        assert len(cases) == 4 and len({labels[r["case"]]["base"] for r in cases}) == 4
        cases.sort(key=lambda x: sha((desk + "/" + x["case"]).encode()))
        instructions = common + (("Full-plan interface:" + full) if desk.startswith("full") else ("Scoped-edit interface:" + patch))
        outputs["packets/" + desk + ".json"] = dump({"instructions": instructions.strip(), "cases": cases})
    source_hashes = {f"authors/{p}-{t}.json": sha((HERE / f"authors/{p}-{t}.json").read_bytes())
                     for p in ("H", "J") for t in ("public", "key")}
    freeze = {"authors": source_hashes, "generated": {k: sha(v) for k,v in outputs.items()}}
    outputs["design/packet-freeze.json"] = dump(freeze)
    for name, data in outputs.items():
        emit(HERE/name, data, args.mode)
    print(len(labels), "cases,", len(packets), "editor desks,", sum(x['key_valid'] for x in validation.values()), "valid keys")


if __name__ == "__main__":
    main()
