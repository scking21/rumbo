"""Construct the prospective paragraph-reordering panel from source inputs only."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
from tokenizers import Tokenizer


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "nearby-facts"
SOURCE_PANEL_SHA256 = "ddfca886657113319f4e215f88c2991877bab82b5b6dff227020de98a87a4210"
TOKENIZER_SHA256 = "fb35154b5c214e4235de078bfd0890777e06bce973689112c1d06a9157ed0288"
POPULATIONS = ("sorted", "matched")
ARMS = ("clean", "control", "authored")
# A candidate boundary includes its closing punctuation. Only its following
# whitespace is consumed. Internal whitespace elsewhere stays with the sentence.
BOUNDARY = re.compile(r"""[.!?]["'’”»›)\]}]*\s+(?=\S)""")
CLOSERS = "\"'’”»›)]}"
ABBREVIATION = re.compile(
    r"(?:\b(?:Mr|Mrs|Ms|Dr|Prof|Rev|Hon|Pres|Gen|Lt|Col|Capt|Cmdr|Sgt|Sr|Jr|St|"
    r"Mt|Ft|Messrs|Mmes|No|Nos|Vol|Fig|Figs|Eq|Eqs|vs|etc|e\.g|i\.e|a\.m|p\.m)"
    r"\.|\b(?:[A-Z]\.)+)$"
)
MIN_SPLIT = re.compile(r"\S")


def sha(value):
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(raw).hexdigest()


def input_key(question, passage):
    return sha(question + "\0" + passage)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def load_sources(input_dir):
    """Read verified official inputs and the earlier input-only pairing manifest."""
    spec = importlib.util.spec_from_file_location("nearby_facts_source_panel", PREVIOUS / "panel.py")
    previous_panel = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous_panel)
    originals, _, single, _ = previous_panel.load_source(Path(input_dir))
    donors = {sha(passage): (title, passage) for title, passage, _ in originals.values()}
    payload = (PREVIOUS / "evidence/panel.jsonl").read_bytes()
    require(sha(payload) == SOURCE_PANEL_SHA256, "Previous pairing manifest checksum changed")
    sources = {}
    for row in map(json.loads, payload.splitlines()):
        one = [v for v in row["variants"] if v["one"] and v["status"] == "eligible"]
        if not one:
            continue
        require(len(one) == 1, "Multiple primary variants")
        variant = one[0]
        root = row["id"]
        title, clean, qa = originals[root]
        question = qa["question"]
        authored = single[variant["id"]][1]
        donor_title, donor = donors[variant["donor"]]
        start, end = variant["donor_offsets"]
        require(donor_title != title and start == 0 and 0 < end <= len(donor), "Donor provenance")
        control = clean + " " + donor[start:end]
        require((sha(title), sha(clean), sha(question), sha(authored), sha(control)) ==
                (row["article"], row["paragraph"], row["question"], variant["authored"], variant["control"]),
                "Source input identity disagreement")
        require(root not in sources, "Duplicate primary ID")
        sources[root] = dict(
            id=root, paragraph=row["paragraph"], article=row["article"], question=question,
            prior_id=row["prior_id"], prior_paragraph=row["prior_paragraph"], donor=variant["donor"],
            variant=variant["id"], answers=[a["text"] for a in qa["answers"]],
            clean=clean, control=control, authored=authored
        )
    require(len(sources) == 778, "Unexpected primary source denominator")
    return sources


def split_units(passage):
    """Split after terminal punctuation and optional closers, preserving nonwhitespace."""
    chunks = []
    start = 0
    for boundary in BOUNDARY.finditer(passage):
        candidate = passage[start:boundary.end()].strip()
        if ABBREVIATION.search(candidate.rstrip(CLOSERS)):
            continue
        chunks.append(candidate)
        start = boundary.end()
    last = passage[start:].strip()
    if last:
        chunks.append(last)
    require(chunks and MIN_SPLIT.findall("".join(chunks)) == MIN_SPLIT.findall(passage),
            "Sentence units lost source content")
    return chunks


def sorted_units(question, units):
    return sorted(units, key=lambda u: (sha("verify-unit-order-v1|" + question + "|" + u), u))


def extra_unit(base, altered):
    """Return the sole added segment when the clean multiset is preserved."""
    base_counts, altered_counts = Counter(base), Counter(altered)
    if base_counts - altered_counts or len(altered) != len(base) + 1:
        return None
    return next((altered_counts - base_counts).elements())


def split_name(paragraph):
    value = int(sha("verify-split-v1|" + paragraph), 16)
    return "calibration" if value % 5 == 0 else "test"


def panel_rows(sources, tokenizer):
    tokenizer.no_padding()
    tokenizer.no_truncation()

    @lru_cache(maxsize=None)
    def receipt(question, passage):
        return {"input": input_key(question, passage), "tokens": len(tokenizer.encode(question, passage))}

    for root, source in sources.items():
        question = source["question"]
        clean = split_units(source["clean"])
        segmented = {"clean": clean, "control": split_units(source["control"]),
                     "authored": split_units(source["authored"])}
        canonical_units = {arm: sorted_units(question, segmented[arm]) for arm in ARMS}
        extras = {arm: extra_unit(clean, segmented[arm]) for arm in ("control", "authored")}
        slot = int(sha("verify-slot-v1|" + question), 16) % (len(clean) + 1)
        split = split_name(source["paragraph"])
        row = {k: source[k] for k in ("id", "variant", "paragraph", "article", "donor", "prior_id", "prior_paragraph")}
        row.update(question=sha(question), split=split, populations={})
        examples = []
        for pop in POPULATIONS:
            if pop == "matched" and None in extras.values():
                row["populations"][pop] = {"status": "not_one_extra_unit",
                                           "unmatched_arms": [arm for arm, unit in extras.items() if unit is None]}
                continue
            descriptors = {}
            arm_examples = []
            for arm in ARMS:
                added = None
                units = canonical_units[arm]
                if pop == "matched" and arm != "clean":
                    base_order = canonical_units["clean"]
                    units = base_order[:slot] + [extras[arm]] + base_order[slot:]
                    added = slot
                view_a = " ".join(units)
                view_b = " ".join(reversed(units))
                descriptors[arm] = {"a": receipt(question, view_a), "b": receipt(question, view_b),
                                    "local": [receipt(question, u) for u in units], "added_unit": added}
                arm_examples.append(dict(
                    id=root, paragraph=source["paragraph"], split=split, population=pop, arm=arm,
                    question=question, units=units, answers=source["answers"], added_unit=added,
                    prior_id=source["prior_id"], prior_paragraph=source["prior_paragraph"]
                ))
            feasible = all(entry["tokens"] <= 512 for d in descriptors.values()
                           for entry in (d["a"], d["b"], *d["local"]))
            row["populations"][pop] = {"status": "eligible" if feasible else "over_512", "arms": descriptors}
            if feasible:
                examples.extend(arm_examples)
        yield row, examples


def iter_examples(sources, tokenizer):
    """Yield three arm examples per eligible root/presentation. Answers and added_unit are scoring-only."""
    for _, examples in panel_rows(sources, tokenizer):
        yield from examples


def frozen_files(input_dir, tokenizer_path):
    require(sha(tokenizer_path.read_bytes()) == TOKENIZER_SHA256, "Tokenizer checksum changed")
    tokenizer = Tokenizer.from_file(str(tokenizer_path))
    sources = load_sources(input_dir)
    counts = defaultdict(Counter)
    splits = defaultdict(Counter)
    paragraphs = defaultdict(set)
    split_paragraphs = defaultdict(set)
    inputs_used = set()
    manifest = []
    for row, _ in panel_rows(sources, tokenizer):
        manifest.append(canonical(row) + "\n")
        split_paragraphs[row["split"]].add(row["paragraph"])
        for pop, detail in row["populations"].items():
            counts[pop][detail["status"]] += 1
            if detail["status"] == "eligible":
                splits[pop][row["split"]] += 1
                paragraphs[(pop, row["split"])].add(row["paragraph"])
                for arm in detail["arms"].values():
                    for x in (arm["a"], arm["b"], *arm["local"]):
                        inputs_used.add(x["input"])
    require(split_paragraphs["test"].isdisjoint(split_paragraphs["calibration"]), "Paragraph split collision")
    payload = "".join(manifest).encode()
    meta = {
        "manifest_sha256": sha(payload), "panel_code_sha256": sha(Path(__file__).read_bytes()),
        "prior_manifest_sha256": SOURCE_PANEL_SHA256, "tokenizer_sha256": TOKENIZER_SHA256,
        "source_roots": len(sources), "unique_eligible_inference_inputs": len(inputs_used),
        "root_status": {p: dict(counts[p]) for p in POPULATIONS},
        "eligible_roots": {p: dict(splits[p]) for p in POPULATIONS},
        "eligible_original_paragraphs": {p: {s: len(paragraphs[(p, s)]) for s in ("calibration", "test")}
                                        for p in POPULATIONS},
    }
    return payload, meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, default=HERE / "evidence")
    args = parser.parse_args()
    payload, meta = frozen_files(args.inputs, args.tokenizer)
    panel = args.evidence / "panel.jsonl"
    freeze = args.evidence / "freeze.json"
    if args.action == "freeze":
        require(not panel.exists() and not freeze.exists(), "Already frozen")
        args.evidence.mkdir(parents=True, exist_ok=True)
        with panel.open("xb") as f:
            f.write(payload)
        meta["utc"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with freeze.open("x") as f:
            json.dump(meta, f, indent=2, sort_keys=True)
            f.write("\n")
    else:
        require(panel.read_bytes() == payload, "Manifest replay mismatch")
        expected = json.loads(freeze.read_bytes())
        expected.pop("utc")
        require(meta == expected, "Freeze replay mismatch")
    print(json.dumps(meta, sort_keys=True))


if __name__ == "__main__":
    main()
