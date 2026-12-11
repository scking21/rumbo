"""Replay the optional blinded, full-transcript source/key audit."""
import argparse
from pathlib import Path
from run import load, save

E = Path(__file__).resolve().parent / "evidence"


def ordered(raw, ids):
    by_id = {r["id"]: r for r in raw}
    assert len(raw) == len(by_id) == len(ids) and set(by_id) == set(ids)
    return [by_id[i] for i in ids]


def reader_packet():
    return {
        "instruction": "For each target reply, use the full chronological transcript to answer the two open questions. Positions are zero-based. Answer in your own words, naming the concrete detail requested. If the evidence leaves it ambiguous, say why. Return an array of objects with fields id, fact, context and ambiguity (null or short text).",
        "items":load(E/"audit-packet.json"),
    }


def reviewer_packet():
    reader = reader_packet()["items"]
    ids = [r["id"] for r in reader]
    replies = ordered(load(E/"auditor-returns.json"),ids)
    keys = [k for bank in load(E/"keys.json") for k in sorted(bank,key=lambda k:k["target"])]
    output = []
    for item,key,reply in zip(reader,keys,replies):
        assert all(isinstance(reply[k],str) and reply[k].strip() for k in ("fact","context"))
        assert reply["ambiguity"] is None or isinstance(reply["ambiguity"],str)
        assert item["turns"][item["target_position"]]["text"] == key["quote"]
        output.append(dict(**item,key=key,answer=reply))
    return {
        "instruction":"Independently assess every full-transcript answer and its case key. Use only this packet. Return fields id, fact_matches, context_matches, quote_suffices_for_fact, context_needs_antecedent and note. The four outcome fields must be booleans. The first two mean the answer agrees semantically with the source and intended answer. Judge the question as written: for the third, could one correctly answer from the target quote alone? For the fourth, does a source antecedent genuinely add evidence required by the context question beyond the quote? Note material ambiguity or redundancy in the author's chosen needed turns, or another source/key issue, when present. Otherwise give a short source-specific explanation.",
        "items":output,
    }


def summarize():
    items = reviewer_packet()["items"]
    grades = ordered(load(E/"reviewer-returns.json"),[r["id"] for r in items])
    fields = ["fact_matches","context_matches","quote_suffices_for_fact","context_needs_antecedent"]
    for grade in grades:
        assert all(type(grade[x]) is bool for x in fields)
        assert isinstance(grade["note"],str) and grade["note"].strip()
    return dict(n=len(grades),auditor_ambiguity=[r["id"] for r in load(E/"auditor-returns.json") if r["ambiguity"]],
                **{x:sum(r[x] for r in grades) for x in fields})


def main():
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=["reader","reviewer","close","replay"])
    a=p.parse_args().stage
    if a=="reader":
        save(E/"auditor-input.json",reader_packet())
    elif a=="reviewer":
        save(E/"reviewer-input.json",reviewer_packet())
    elif a=="close":
        save(E/"audit-summary.json",summarize())
    else:
        assert reader_packet()==load(E/"auditor-input.json")
        assert reviewer_packet()==load(E/"reviewer-input.json")
        assert summarize()==load(E/"audit-summary.json")
        print("Verified all full-transcript audit inputs, first answers and grades.")


if __name__=="__main__":
    main()
