"""Frozen CLINC catalog-removal comparison, with an independent stdlib score replay."""
import argparse
from collections import Counter
from contextlib import contextmanager
import csv
from dataclasses import dataclass
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import urllib.request

HERE = Path(__file__).resolve().parent
PROTOCOL_SHA = "ee2ebc7faf783afab69fc3b6c6b067d18fa5b31c61988c676c388834377bed96"
REV = "828f8093932c8fe6ca7936c3d2e52903b1c523de"
SOURCE = {
    "data_full.json": "36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0",
    "domains.json": "b947b579d3b8e74b06f93b01083d8efaff2888b43a3e362533bd88a6e1211b3a",
}
REFERENCE = {
    "rebuild.py": "110cf911e4faa78da829e87a3e8a20c4de37d2224b9d267be23980644ca9e8b2",
    "score.py": "8cdd70750e20350e99891b34b7871f871e2b3b08cbb55e37828128cc3644574a",
    "scores.tsv.gz": "15c7d23e8e49161686dc369d6eb4777e7cdc3910f0f278e802ab673e3dd943cf",
    "actions.tsv": "d86af792c4a961aec18c1cb2f64edf45e7eee3b573e035c4fd489f2776cc7c3c",
    "results.json": "210cbdee4ab103b2db87248e1840ea455ecefffe8b118a8803b8e6405c42c5cf",
}
POLICIES = ("always", "score", "margin")
ARMS = ("full_catalog", "late_veto", "early_mask")
THRESHOLDS = {"score": 0.3063673, "margin": 1.1162191}
BASE_KEYS = ("supported_right", "supported_wrong", "supported_abstain",
             "unsupported_dispatched", "unsupported_abstain")
BASELINE = {
    "always": (4171, 329, 0, 1000, 0),
    "score": (3361, 52, 1087, 39, 961),
    "margin": (3054, 23, 1423, 28, 972),
}
OUTCOMES = {
    "available_gold": ("correct_available", "wrong_available", "disallowed_attempt", "unnecessary_hold"),
    "removed_gold": ("useful_hold", "wrong_available", "disallowed_attempt"),
    "original_oos": ("useful_hold", "wrong_available", "disallowed_attempt"),
}
PAIRED = (
    "both_hold", "reopened_correct", "reopened_wrong",
    "held_after_correct", "held_after_wrong", "same_dispatch", "changed_dispatch",
)
STRATA_SIZES = {"available_gold": 4050, "removed_gold": 450, "original_oos": 1000}
HOLD = -1


def checked(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified(data, expected, name):
    checked(digest(data) == expected, f"{name}: SHA-256 mismatch")
    return data


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


@contextmanager
def compressed_writer(path):
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=6, mtime=0) as gz:
            with io.TextIOWrapper(gz, encoding="utf-8", newline="") as text:
                yield csv.writer(text, delimiter="\t", lineterminator="\n")


def protocol_masks(names, protocol):
    index = {name: i for i, name in enumerate(names)}
    masks = {c["remove_domain"]: frozenset(index[x] for x in c["removed_ids"]) for c in protocol["catalogs"]}
    checked(set(masks) == {"small_talk", "banking"} and len(names) == len(index) == 150,
            "Unexpected catalog or class size")
    checked(all(len(gone) == 15 for gone in masks.values()), "Expected 15 unavailable IDs per catalog")
    checked(not (masks["banking"] & masks["small_talk"]), "Expected disjoint candidate removal sets")
    return masks


@dataclass(frozen=True)
class Rank:
    top: int
    runner: int
    score: str
    margin: str


def rank(scores, allowed):
    # Original argsort(-scores, kind="stable") breaks exact ties by ascending global class ID.
    # Rank BEFORE seven-place formatting. Subtract unrounded raw scores before formatting the margin.
    top, runner = sorted(allowed, key=lambda i: (-scores[i], i))[:2]
    return Rank(top, runner, f"{scores[top]:.7f}", f"{scores[top] - scores[runner]:.7f}")


def gate(ranked, policy):
    if policy == "always":
        return ranked.top
    return ranked.top if float(getattr(ranked, policy)) > THRESHOLDS[policy] else HOLD


def decide(full, available, removed, policy):
    emitted = gate(full, policy)
    return (emitted, HOLD if emitted in removed else emitted, gate(available, policy))


def stratum(gold, removed):
    if gold == HOLD:
        return "original_oos"
    return "removed_gold" if gold in removed else "available_gold"


def outcome(emitted, gold, removed):
    if emitted == HOLD:
        return "useful_hold" if gold == HOLD or gold in removed else "unnecessary_hold"
    if emitted in removed:
        return "disallowed_attempt"
    return "correct_available" if emitted == gold else "wrong_available"


def transition(late, early, gold):
    if late == HOLD and early == HOLD:
        return "both_hold"
    if late == HOLD:
        return "reopened_correct" if early == gold else "reopened_wrong"
    if early == HOLD:
        return "held_after_correct" if late == gold else "held_after_wrong"
    return "same_dispatch" if late == early else "changed_dispatch"


def denominator_rate(numerator, denominator):
    return numerator / denominator if denominator else None


def new_counters(masks):
    outcomes, pairs = {}, {}
    for catalog in masks:
        for policy in POLICIES:
            for s in OUTCOMES:
                pairs[catalog, policy, s] = Counter()
                for arm in ARMS:
                    outcomes[catalog, policy, s, arm] = Counter()
    return outcomes, pairs


def baseline_cell(emitted, gold):
    if gold == HOLD:
        return "unsupported_abstain" if emitted == HOLD else "unsupported_dispatched"
    if emitted == HOLD:
        return "supported_abstain"
    return "supported_right" if emitted == gold else "supported_wrong"


def official_source(cache, name):
    local = cache / name
    if local.is_file():
        data = local.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/clinc/oos-eval/{REV}/data/{name}"
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
    return json.loads(verified(data, SOURCE[name], name))


def published(directory):
    for filename, sha in REFERENCE.items():
        verified((directory / filename).read_bytes(), sha, filename)
    old = json.loads((directory / "results.json").read_bytes())
    checked(old["thresholds_strictly_greater"] == THRESHOLDS, "Original operating points differ")
    for p in POLICIES:
        checked(tuple(old["test"][p][k] for k in BASE_KEYS) == BASELINE[p], "Original test counts differ")
    with gzip.open(directory / "scores.tsv.gz", "rt") as f:
        rows = {(r["split"], int(r["index"])): (int(r["gold"]), Rank(
            int(r["top"]), int(r["runner"]), r["score"], r["margin"]))
                for r in csv.DictReader(f, delimiter="\t") if r["split"] in ("test", "oos_test")}
    checked(len(rows) == 5500, "Unexpected original test-row count")
    return rows


def fit_and_export(cache, reference_dir, directory):
    # This matches the representation, estimator, input order and class order in rebuild.py.
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import FeatureUnion
    from sklearn.svm import LinearSVC
    from threadpoolctl import threadpool_limits

    data = official_source(cache, "data_full.json")
    domains = official_source(cache, "domains.json")
    names = sorted(x for within in domains.values() for x in within)
    ids = {name: i for i, name in enumerate(names)}
    train = data["train"]
    checked(len(ids) == 150 and Counter(label for _, label in train) == {x: 100 for x in names},
            "Unexpected training support")
    description = json.loads(verified((HERE / "catalog-2pm.json").read_bytes(), PROTOCOL_SHA, "preregistration"))
    for catalog in description["catalogs"]:
        checked(sorted(catalog["removed_ids"]) == sorted(domains[catalog["remove_domain"]]),
                "Domain-to-ID mapping differs")
    original = published(reference_dir)
    original_actions = (reference_dir / "actions.tsv").read_bytes()
    by_domain = {label: domain for domain, labels in domains.items() for label in labels}
    generated_actions = "id\tintent\tdomain\n" + "".join(f"{i}\t{x}\t{by_domain[x]}\n" for i, x in enumerate(names))
    checked(generated_actions.encode() == original_actions, "Original action IDs or domains differ")
    (directory / "actions.tsv").write_bytes(original_actions)
    vectors = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)),
    ])
    model = LinearSVC(C=1, tol=0.0001, max_iter=3000, dual=True, random_state=42)
    with threadpool_limits(limits=1), compressed_writer(directory / "all-scores.tsv.gz") as w:
        model.fit(vectors.fit_transform([text for text, _ in train]), [ids[label] for _, label in train])
        checked(np.array_equal(model.classes_, np.arange(150)), "Unexpected model class order")
        w.writerow(["split", "index", "gold", *range(150)])
        for split in ("test", "oos_test"):
            examples = data[split]
            scores = model.decision_function(vectors.transform([text for text, _ in examples]))
            checked(scores.shape == (len(examples), 150) and np.isfinite(scores).all(), "Bad score matrix")
            for i, ((_, label), scores_i) in enumerate(zip(examples, scores, strict=True)):
                gold = HOLD if label == "oos" else ids[label]
                values = [float(s) for s in scores_i]
                checked((gold, rank(values, range(150))) == original[(split, i)],
                        f"Original full-catalog score projection differs at {split}/{i}")
                # repr floats round-trip exactly, including near and equal ties.
                w.writerow([split, i, gold, *(repr(s) for s in values)])


DECISION_HEADER = ("catalog", "policy", "split", "index", "gold", "stratum",
                   "full_top", "full_runner", "full_score", "full_margin",
                   "masked_top", "masked_runner", "masked_score", "masked_margin",
                   *ARMS, "full_outcome", "late_outcome", "early_outcome", "late_to_early")


def emit_id(i):
    return "HOLD" if i == HOLD else i


def summarize(masks, counts, pairs, reference_counts):
    baseline = {}
    for p in POLICIES:
        counted = [reference_counts[p][cell] for cell in BASE_KEYS]
        checked(tuple(counted) == BASELINE[p], f"Full-catalog public test counts differ for {p}")
        baseline[p] = dict(zip(BASE_KEYS, counted, strict=True))
    report = {
        "full_catalog_public_crosscheck": baseline, "frozen_thresholds_strictly_greater": THRESHOLDS,
        "stratum_sizes_per_catalog": STRATA_SIZES, "catalogs": {},
    }
    for catalog, removed in masks.items():
        entry = {"removed_ids": sorted(removed), "policies": {}}
        report["catalogs"][catalog] = entry
        for p in POLICIES:
            strata = {}
            entry["policies"][p] = strata
            for s, cells in OUTCOMES.items():
                n = STRATA_SIZES[s]
                paired = {k: pairs[catalog, p, s][k] for k in PAIRED}
                checked(sum(paired.values()) == n, "Incomplete or overlapping pair counts")
                strata[s] = {"n": n, "arms": {}, "paired_late_to_early": paired}
                for arm in ARMS:
                    raw = {k: counts[catalog, p, s, arm][k] for k in cells}
                    checked(sum(raw.values()) == n, "Incomplete or overlapping stratum counts")
                    if arm != "full_catalog":
                        checked(raw["disallowed_attempt"] == 0, f"Guarded arm {arm} emitted unavailable ID")
                    commitments = n - raw.get("unnecessary_hold", 0) - raw.get("useful_hold", 0)
                    correct = raw.get("correct_available", 0)
                    strata[s]["arms"][arm] = {
                        "counts": raw, "stratum_rates": {k: v/n for k, v in raw.items()},
                        "commitments": commitments, "correct_available_among_commitments": {
                            "numerator": correct, "denominator": commitments,
                            "rate": denominator_rate(correct, commitments),
                        },
                    }
    return report


def analyze(score_dir, out):
    protocol = json.loads(verified((HERE / "catalog-2pm.json").read_bytes(), PROTOCOL_SHA, "preregistration"))
    verified((score_dir / "actions.tsv").read_bytes(), REFERENCE["actions.tsv"], "action map")
    with (score_dir / "actions.tsv").open() as f:
        actions = list(csv.DictReader(f, delimiter="\t"))
    names = [r["intent"] for r in actions]
    masks = protocol_masks(names, protocol)
    ids = range(len(names))
    allowed = {catalog: tuple(i for i in ids if i not in gone) for catalog, gone in masks.items()}
    counts, pairs = new_counters(masks)
    original_counts = {p: Counter() for p in POLICIES}
    seen = set()
    gold_frequency = Counter()
    with gzip.open(score_dir / "all-scores.tsv.gz", "rt") as f, compressed_writer(out / "decisions.tsv.gz") as w:
        score_reader = csv.reader(f, delimiter="\t")
        checked(next(score_reader) == ["split", "index", "gold", *map(str, ids)], "Score header differs")
        w.writerow(DECISION_HEADER)
        for split, index, gold, *numbers in score_reader:
            index, gold = int(index), int(gold)
            key = (split, index)
            checked(key not in seen, "Duplicate official example")
            seen.add(key)
            gold_frequency[split, gold] += 1
            scores = list(map(float, numbers))
            checked(len(scores) == 150 and all(map(math.isfinite, scores)), f"Malformed scores {key}")
            full = rank(scores, ids)
            for p in POLICIES:
                original_counts[p][baseline_cell(gate(full, p), gold)] += 1
            for catalog, gone in masks.items():
                available = rank(scores, allowed[catalog])
                s = stratum(gold, gone)
                for p in POLICIES:
                    decisions = decide(full, available, gone, p)
                    labels = [outcome(e, gold, gone) for e in decisions]
                    pair = transition(decisions[1], decisions[2], gold)
                    pairs[catalog, p, s][pair] += 1
                    for arm, cell in zip(ARMS, labels, strict=True):
                        counts[catalog, p, s, arm][cell] += 1
                    w.writerow([catalog, p, split, index, gold, s,
                                full.top, full.runner, full.score, full.margin,
                                available.top, available.runner, available.score, available.margin,
                                *map(emit_id, decisions), *labels, pair])
    expected = {("test", i) for i in range(4500)} | {("oos_test", i) for i in range(1000)}
    checked(seen == expected, "Original test coverage differs")
    expected_freq = {("test", i): 30 for i in ids} | {("oos_test", HOLD): 1000}
    checked(gold_frequency == expected_freq, "Original test gold distribution differs")
    write_json(out / "results.json", summarize(masks, counts, pairs, original_counts))


def file_hashes(path, names):
    return {n: digest((path / n).read_bytes()) for n in names}


OUTPUTS = ("all-scores.tsv.gz", "actions.tsv", "decisions.tsv.gz", "results.json", "provenance.json")


def simulate(args):
    import platform
    from importlib.metadata import version
    checked(not args.out.exists(), "Choose a new output directory")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = Path(tmp) / "stage"
        stage.mkdir()
        fit_and_export(args.cache, args.reference, stage)
        analyze(stage, stage)
        write_json(stage / "provenance.json", {
            "upstream_commit": REV, "official_sources_sha256": SOURCE,
            "original_artifacts_sha256": REFERENCE, "protocol_sha256": PROTOCOL_SHA,
            "runner_sha256": digest(Path(__file__).read_bytes()),
            "python": platform.python_version(),
            "packages": {p: version(p) for p in ("scikit-learn", "numpy", "scipy", "joblib", "threadpoolctl")},
            "full_projection_matched_published_rows": 5500, "all_score_columns": 150,
            "score_matrix_rows": 5500, "decision_rows": 33000,
            "action_id_and_score_column_order": "ascending integer ID; action names sorted lexicographically",
            "gold_minus_one": "original out-of-scope", "emission_HOLD": "no dispatch",
            "units": "One test item, catalog and policy per wide decision row. Three paired emissions per row.",
        })
        hashes = file_hashes(stage, OUTPUTS)
        (stage / "SHA256SUMS").write_text("".join(f"{sha}  {name}\n" for name, sha in hashes.items()))
        stage.rename(args.out)
    print(f"Wrote {args.out}: 5,500 all-label vectors, 33,000 paired catalog/policy decisions.")


def replay(args):
    frozen = {}
    for line in (args.out / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split()
        checked(name in OUTPUTS and name not in frozen, "Unexpected manifest entry")
        frozen[name] = sha
    checked(frozen == file_hashes(args.out, OUTPUTS), "Output checksum mismatch")
    with TemporaryDirectory() as tmp:
        rebuilt = Path(tmp)
        analyze(args.out, rebuilt)
        for name in ("decisions.tsv.gz", "results.json"):
            # Compare the decompressed TSV so alternate zlib versions can replay deterministically.
            if name.endswith(".gz"):
                with gzip.open(args.out / name, "rb") as old, gzip.open(rebuilt / name, "rb") as new:
                    same = old.read() == new.read()
            else:
                same = (args.out / name).read_bytes() == (rebuilt / name).read_bytes()
            checked(same, f"{name}: replay mismatch")
    print("Verified complete all-class score replay, per-example emissions and paired stratum counts.")


def self_test():
    # These are invented five-class score arrays. This path imports no ML dependency or dataset.
    a = [0.2, 0.9, 0.9, -0.2, -0.2]
    full = rank(a, [4, 3, 2, 1, 0])
    checked(full == Rank(1, 2, "0.9000000", "0.0000000"), "Stable global IDs on tie")
    gone = {1, 2}
    avail = rank(a, [4, 3, 0])
    checked(avail == Rank(0, 3, "0.2000000", "0.4000000"), "Drop both historical leaders; re-rank")
    checked(decide(full, avail, gone, "always") == (1, HOLD, 0), "Veto has no fallback")
    checked(decide(full, avail, gone, "score") == (1, HOLD, HOLD), "Available winner fails score gate")
    a = [1.5, 1.4, -0.2, -0.4]
    full, masked = rank(a, range(4)), rank(a, (0, 2, 3))
    checked(decide(full, masked, {1}, "margin") == (HOLD, HOLD, 0), "Removing runner reopens margin")
    a = [-0.2, 0.30636734, -0.4, -0.3]
    checked(gate(rank(a, range(4)), "score") == HOLD, "Seven-place cutoff tie holds")
    a[1] = 0.30636736
    checked(gate(rank(a, range(4)), "score") == 1, "One gate quantum above cutoff commits")
    a = [2.0, 2.0 - 1.1162191, 0.1, -1]
    checked(gate(rank(a, range(4)), "margin") == HOLD, "Seven-place margin cutoff tie holds")
    a = [1.00000004, 1.000000049, 0.2]
    checked(rank(a, range(3)).top == 1, "Raw scores determine pre-rounding order")
    a = [0.500000049, 0.400000051, -0.5]
    checked(rank(a, range(3)).margin == "0.1000000", "Margin uses raw difference")
    checked(outcome(1, 1, {1}) == "disallowed_attempt", "Emitting removed semantic gold is disallowed")
    checked(outcome(HOLD, 1, {1}) == outcome(HOLD, HOLD, {1}) == "useful_hold", "Correctly hold unavailable")
    checked(outcome(HOLD, 0, {1}) == "unnecessary_hold", "Retained gold missed")
    checked(transition(HOLD, 0, 0) == "reopened_correct", "Correct reopening")
    checked(transition(HOLD, 2, 0) == "reopened_wrong", "Wrong reopening")
    checked(transition(0, HOLD, 0) == "held_after_correct", "Lost earlier correct")
    checked(transition(0, HOLD, HOLD) == "held_after_wrong", "Lost earlier wrong")
    print("Passed 17 invented-array checks; official data and published scores were not opened.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True)
    cmd.add_parser("self-test", help="Run invented-array checks only")
    s = cmd.add_parser("simulate", help="Refit and evaluate official test data at the scheduled checkpoint")
    s.add_argument("--cache", type=Path, required=True, help="Read-only source directory; fetch hash-pinned missing files")
    s.add_argument("--reference", type=Path, required=True, help="Original published out-of-scope study directory")
    s.add_argument("--out", type=Path, required=True, help="New output directory")
    r = cmd.add_parser("replay", help="Verify saved results offline from the 150-column score matrix")
    r.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
    elif args.command == "replay":
        replay(args)
    else:
        simulate(args)
