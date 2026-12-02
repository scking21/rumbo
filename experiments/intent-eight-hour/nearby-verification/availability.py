"""Check whether reordering retains accepted answer strings; never selects evaluation rows."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path

from tokenizers import Tokenizer

from panel import load_sources, iter_examples
from policy import normalize


def membership(text, answers):
    text = " " + normalize(text) + " "
    return {a for a in answers if " " + a + " " in text}


def availability(inputs, tokenizer):
    result = defaultdict(Counter)
    for e in iter_examples(load_sources(inputs),tokenizer):
        u = e["units"]
        accepted = {normalize(s) for s in e["answers"]} - {""}
        raw = set(e["answers"]) - {""}
        local_raw = {a for a in raw if any(a in unit for unit in u)}
        both_raw = {a for a in local_raw if a in " ".join(u) and a in " ".join(reversed(u))}
        forward = membership(" ".join(u),accepted)
        reverse = membership(" ".join(reversed(u)),accepted)
        local = set().union(*(membership(s,accepted) for s in u))
        group = result[e["split"],e["population"],e["arm"]]
        group["questions"] += 1
        group["same_verbatim_annotation_substring_in_both_full_views_and_a_local_unit"] += bool(both_raw)
        group["at_least_one_accepted_string_in_forward"] += bool(forward)
        group["at_least_one_accepted_string_in_reverse"] += bool(reverse)
        group["at_least_one_accepted_string_in_an_individual_unit"] += bool(local)
        group["same_accepted_string_in_both_full_views_and_a_local_unit"] += bool(forward & reverse & local)
    nested = {}
    for (split,pop,arm),values in result.items():
        nested.setdefault(split,{}).setdefault(pop,{})[arm] = dict(values)
    return nested


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--inputs",required=True,type=Path)
    parser.add_argument("--tokenizer",required=True,type=Path)
    opts=parser.parse_args()
    data=availability(opts.inputs,Tokenizer.from_file(str(opts.tokenizer)))
    print(json.dumps(data,indent=2,sort_keys=True))
