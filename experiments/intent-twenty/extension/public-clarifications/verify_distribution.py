#!/usr/bin/env python3
"""Screen public files for private packets and substantial quotation of selected records."""
import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
REQUIRED = {
    "README.md", "REGISTER.md", "REPEAT.md", "READER.txt", "cases.json", "first-freeze.json",
    "frame-counts.json", "freeze.sha256", "registration.json", "repeat-first-freeze.json",
    "repeat-map.json", "repeat-registration.json", "repeat-replay.json", "repeat-summary.json",
    "repeat.py", "replay.json", "score.py", "sensitivity.py", "study.py", "support-input.txt",
    "verify_independent.py", "verify_repeat.py", "verify_distribution.py",
    "scores/observations.csv", "scores/topics.csv", "scores/normalized-first.csv",
    "scores/summary.json", "scores/exploratory.json"
} | {f"{d}/first-{i}.txt" for d in ("first","repeat-first") for i in range(4)}
AUXILIARY = {"distribution.json", "SHA256SUMS"}

def tokens(t):
    return tuple(re.findall(r"[a-z0-9]+",t.casefold()))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("dataset",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    source=a.dataset.read_bytes()
    assert sha256(source).hexdigest()=="da3c775efcb88e0cb48a530445812ee2a896d36b443459c7847cfdcef8024838"
    data=json.loads(source)
    files={f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*") if f.is_file()}
    assert files-AUXILIARY==REQUIRED, sorted((files-AUXILIARY)^REQUIRED)
    for p in ROOT.rglob("*"):
        assert not p.is_symlink()
    for group in ("first","repeat-first"):
        for i in range(4):
            lines=(ROOT/group/f"first-{i}.txt").read_text("ascii").splitlines()
            assert len(lines)==16 and all(re.fullmatch(r"[a-f0-9]{12} [A-Z] [A-Z?]",line) for line in lines)
    cases=json.loads((ROOT/"cases.json").read_text())
    pairs={(int(c["topic_id"]),str(c["question_id"])) for c in cases}
    selected=[i for i,uid in data["topic_facet_question_id"].items() if (int(uid.split("-")[0]),uid.split("-")[-1]) in pairs]
    source_ngrams=set()
    source_whole=set()
    for i in selected:
        for key in ("topic","topic_desc","facet_desc","question","answer"):
            words=tokens(data[key][i])
            source_ngrams.update(words[j:j+7] for j in range(len(words)-6))
            if len(words)>=4:
                source_whole.add(words)
    hits=[]
    for name in sorted(REQUIRED):
        words=tokens((ROOT/name).read_text())
        ngrams={words[j:j+7] for j in range(len(words)-6)}
        short_whole={words[j:j+k] for k in (4,5,6) for j in range(len(words)-k+1)}
        if source_ngrams & ngrams or source_whole & short_whole:
            hits.append(name)
    assert not hits, f"Review possible source text in {hits}"
    v={"screened_public_files":len(REQUIRED),"source_rows_in_selected_topic_question_groups":len(selected),
       "distinct_protected_7grams":len(source_ngrams),"complete_fields_of_4_or_more_tokens_checked":len(source_whole),
       "substantial_text_matches":0,"raw_code_only_lines":128,"allowlist_complete":True,
       "scope":"Normalized seven-token fragments and complete four-to-six-token fields in selected case groups. Short coincidental phrases, paraphrases and training exposure are outside this check."}
    out=json.dumps(v,indent=2,sort_keys=True)+"\n"
    if a.out:
        a.out.write_text(out)
    else:
        print(out,end="")

if __name__=="__main__":
    main()
