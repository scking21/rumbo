"""Replay the sealed showcase shortlist evaluation with Python's standard library."""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import runpy
import shutil
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
LANE = Path("lanes/02_topk/experiment.py")
LANE_HASH = "773b7ebf08b1353a8ac195d69a7f757ae21d2984e079ebaac466c10ad4eed6c9"
HASHES = {
    "model/model.py": "aa1d3e648bc5a8b776c0f082364ebfff9b36c04ad47dc0b95694dd903d870fd2",
    "sealed/holdout.json": "89f9dd63c6194a1460f484f20ea4f2c33f1f7090463f71db2dbea0ee0f95a4e0",
    "sealed/check.json": "bc71115d463c282a595bfab735976f9e2afb7ab618880148725740f5fb1ce478",
    "sealed/holdout-receipt.json": "ffca1edc2103a8d29379bb7f2ab3545fb729101503486b96808b497dea50406d",
    "author-format.json": "67b7791b0e5c2c890b36cf9a1f5252446b925390fb7ba7611c716fb292cd6415",
}
METHODS = ("original_baseline", "original_candidate", "repair")


def check_file(path, expected):
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Frozen file digest mismatch: {path}")


def get_lane(explicit):
    if explicit is not None:
        path = explicit.resolve(strict=True)
    else:
        path = next((base / LANE for base in (HERE, *HERE.parents)
                     if (base / LANE).is_file()), None)
        if path is None:
            raise SystemExit("Pass --lane PATH to the original lanes/02_topk/experiment.py file.")
    check_file(path, LANE_HASH)
    return path


def checked_cases():
    for name, expected in HASHES.items():
        check_file(HERE / name, expected)
    cases = json.loads((HERE / "sealed/holdout.json").read_bytes())
    review = json.loads((HERE / "sealed/check.json").read_bytes())
    receipt = json.loads((HERE / "sealed/holdout-receipt.json").read_bytes())
    digest = HASHES["sealed/holdout.json"]
    if receipt["sha256"] != digest or review["holdout_sha256"] != digest:
        raise ValueError("The receipt or independent review identifies a different holdout.")
    if receipt["rows"] != len(cases) or receipt["predictions_run"] is not False:
        raise ValueError("Unexpected holdout receipt.")
    for number, (case, item) in enumerate(zip(cases, review["items"], strict=True), 1):
        if (item["item"], item["disposition"], item["independent_action"]) != (number, "agree", case["gold"]):
            raise ValueError(f"Independent reference mismatch on item {number}.")
    return cases


def run_prediction(predict, public, gold):
    # Only the public case enters the predictor. All three receive independent copies.
    try:
        answer = predict(deepcopy(public))
    except Exception as exc:
        return {"prediction": None, "exception": {"type": type(exc).__name__, "message": str(exc)}, "exact": False}
    return {"prediction": answer, "exception": None, "exact": answer == gold}


def score(cases, lane, model):
    methods = (lane["baseline"], lane["candidate"], model["predict"])
    rows = []
    for number, example in enumerate(cases, 1):
        public, gold = example["case"], example["gold"]
        results = {name: run_prediction(fn, public, gold)
                   for name, fn in zip(METHODS, methods, strict=True)}
        try:
            parsed = asdict(model["parse"](deepcopy(public)))
        except model["UnparsedRequest"]:
            parsed = None
        rows.append({
            "item": number, "family": example["family"], "request": public["request"],
            "gold": gold, "results": results, "repair_parse": parsed,
        })
    return rows


def summarize(rows):
    summary = {"items": len(rows), "reference_agreement": len(rows), "methods": {}, "paired": {}}
    for name in METHODS:
        results = [row["results"][name] for row in rows]
        exact = sum(res["exact"] for res in results)
        errors = Counter(res["exception"]["type"] for res in results if res["exception"] is not None)
        summary["methods"][name] = {
            "exact": exact, "incorrect_action": len(rows) - exact - errors.total(),
            "exceptions": dict(sorted(errors.items())),
            "miss_items": [row["item"] for row in rows if not row["results"][name]["exact"]],
        }
    for first, second in combinations(METHODS, 2):
        paired = {"both_exact": 0, "first_only": 0, "second_only": 0, "neither_exact": 0}
        categories = {(True, True): "both_exact", (True, False): "first_only",
                      (False, True): "second_only", (False, False): "neither_exact"}
        for row in rows:
            a, b = (row["results"][name]["exact"] for name in (first, second))
            paired[categories[a, b]] += 1
        summary["paired"][f"{first} vs {second}"] = paired
    for key, values in (("reference_action", [r["gold"]["action"] for r in rows]),
                        ("family", [r["family"] for r in rows])):
        groups = {}
        for row, value in zip(rows, values, strict=True):
            group = groups.setdefault(value, dict.fromkeys(("items", *METHODS), 0))
            group["items"] += 1
            for name in METHODS:
                group[name] += int(row["results"][name]["exact"])
        summary[f"exact_by_{key}"] = groups
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", type=Path, help="path to the original lane's experiment.py")
    parser.add_argument("--output", type=Path, help="write regenerated results to this directory instead of verifying the published results")
    args = parser.parse_args()
    cases = checked_cases()
    lane_file = get_lane(args.lane)

    # The frozen parser expects its executor at a fixed relative path. Give it
    # the verified source at that path, including when replay runs outside the repo.
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / LANE).parent.mkdir(parents=True)
        shutil.copyfile(lane_file, root / LANE)
        shutil.copyfile(HERE / "model/model.py", root / "model.py")
        model = runpy.run_path(str(root / "model.py"))
        rows = score(cases, model["_lane"], model)

    summary = summarize(rows)
    files = {
        "predictions.jsonl": "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows),
        "summary.json": json.dumps(summary, sort_keys=True, indent=2) + "\n",
    }
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        for name, contents in files.items():
            (args.output / name).write_bytes(contents.encode("utf-8"))
    else:
        for name, contents in files.items():
            if (HERE / name).read_bytes() != contents.encode("utf-8"):
                raise SystemExit(f"Recorded result differs from replay: {name}")
        print("Verified predictions.jsonl and summary.json byte for byte.")
    scores = (f"{name} {summary['methods'][name]['exact']}/{len(rows)}" for name in METHODS)
    print(", ".join(scores))


if __name__ == "__main__":
    main()
