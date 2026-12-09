"""Score the committed blind responses; keep exact evidence for auditing a human or model answer."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def read(path):
    return json.loads(path.read_text())


def score(packets, target):
    mapping=read(packets/"map.json")
    by_token={v["token"]:v for v in mapping}
    if len(mapping)!=len(by_token):
        raise ValueError("duplicate scored tokens")
    by_case=defaultdict(list)
    for assignment in mapping:
        by_case[(assignment["group"],assignment["case"])].append(assignment)
    for assignments in by_case.values():
        if (len(assignments)!=5 or len({v["arm"] for v in assignments})!=5
                or sorted(v["reader"] for v in assignments)!=list(range(5))
                or len({v["key"] for v in assignments})!=1):
            raise ValueError("case must have one reading per arm and a consistent key")
    verdicts, views = [], []
    for n in range(5):
        inputs=read(packets/f"packet-{n}.json")
        answers=read(packets/f"answers-{n}.json")
        responses={x["token"]:x for x in answers}
        expected={k for k,v in by_token.items() if v["reader"]==n}
        if (len(answers)!=len(expected) or len(inputs)!=len(expected) or set(responses)!=expected
                or {x["token"] for x in inputs}!=expected):
            raise ValueError(f"missing, duplicated or unexpected response, reader {n}")
        for q in inputs:
            token=q["token"]
            row=by_token[token]
            choice=responses[token]["choice"]
            if choice not in ("A","B","C","?"):
                raise ValueError("unknown reader choice")
            if choice==row["key"]:
                outcome="correct"
            elif choice=="?":
                outcome="abstain"
            else:
                outcome="wrong"
            raw=q["evidence"]
            verdicts.append(dict(**row,choice=choice,outcome=outcome,reason=responses[token]["reason"],
                                 view_sha256=hashlib.sha256(raw.encode()).hexdigest()))
            views.append(dict(**q,reader=n))
    target.parent.mkdir(parents=True,exist_ok=True)
    verdicts.sort(key=lambda r:(r["group"],r["case"],r["arm"]))
    target.with_suffix(".json").write_text(json.dumps(verdicts,indent=2,ensure_ascii=False)+"\n")
    with target.with_suffix(".views.jsonl.gz").open("wb") as f:
        with gzip.GzipFile(fileobj=f,mode="wb",mtime=0) as out:
            for view in sorted(views,key=lambda r:r["token"]):
                out.write((json.dumps(view,ensure_ascii=False)+"\n").encode())
    counts={}
    for v in verdicts:
        counts.setdefault(v["group"]+"/"+v["arm"],Counter())[v["outcome"]]+=1
    return counts


def verify_published():
    from fixtures.hard_cases import build_cases as hard_cases
    from reader_packets import packets

    results = Path(__file__).resolve().parent / "results"
    summaries = {}
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name in ("reader-verdicts", "hard-verdicts"):
            directory = work / name
            if name == "hard-verdicts":
                packets(directory, hard_cases(), prefix="hard")
            else:
                packets(directory)
            published = read(results / f"{name}.json")
            for reader in range(5):
                answers = [
                    {k: row[k] for k in ("token", "choice", "reason")}
                    for row in published if row["reader"] == reader
                ]
                (directory / f"answers-{reader}.json").write_text(json.dumps(answers))
            prefix = directory / "replay"
            summaries[name] = score(directory, prefix)
            if read(prefix.with_suffix(".json")) != published:
                raise ValueError(f"answers, assignments, or scoring differ in {name}")
            suffix = ".views.jsonl.gz"
            with gzip.open(prefix.with_suffix(suffix), "rb") as actual:
                with gzip.open(results / (name + suffix), "rb") as expected:
                    if actual.read() != expected.read():
                        raise ValueError(f"regenerated views differ in {name}")
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packets", type=Path, nargs="?")
    parser.add_argument("result_prefix", type=Path, nargs="?")
    parser.add_argument("--verify-published", action="store_true",
                        help="regenerate both trials and check the archived views and verdicts")
    args = parser.parse_args()
    if args.verify_published:
        if args.packets or args.result_prefix:
            parser.error("--verify-published takes no paths")
        counts = verify_published()
    else:
        if not (args.packets and args.result_prefix):
            parser.error("supply the reader packet directory and output prefix")
        counts = score(args.packets, args.result_prefix)
    print(json.dumps(counts, sort_keys=True, indent=2))
