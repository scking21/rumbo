"""Count exact input reuse against the earlier study using only source manifests."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from tokenizers import Tokenizer

from panel import PREVIOUS, input_key, iter_examples, load_sources, sha


def overlap(inputs, tokenizer, receipt_pair=None):
    earlier = set()
    for line in (PREVIOUS / "evidence/panel.jsonl").read_bytes().splitlines():
        r=json.loads(line)
        if r["clean_tokens"]>512:
            continue
        passages = [r["paragraph"]]
        for v in r["variants"]:
            if v["status"]=="eligible":
                passages += [v["authored"],v["control"]]
        earlier.update((r["question"],p) for p in passages)
    if len(earlier)!=6032:
        raise ValueError("Unexpected earlier source frame")
    all_inputs, seen_earlier = set(),{}
    counts = Counter()
    for example in iter_examples(load_sources(inputs),tokenizer):
        q = example["question"]
        qhash = sha(q)
        u = example["units"]
        texts = [("A"," ".join(u)),("B"," ".join(reversed(u))),*(("unit",x) for x in u)]
        for role,text in texts:
            inp = input_key(q,text)
            all_inputs.add(inp)
            if (qhash,sha(text)) in earlier:
                seen_earlier[inp] = sha(qhash+"|"+sha(text))
                counts[example["split"],example["population"],example["arm"],role] += 1
    group = {}
    for (split,pop,arm,role),value in sorted(counts.items()):
        group.setdefault(split,{}).setdefault(pop,{}).setdefault(arm,{})[role] = value
    result = {"earlier_unique_inputs":len(earlier),"current_unique_inputs":len(all_inputs),
              "exact_previously_evaluated_unique_inputs":len(seen_earlier),"overlapping_instances":group}
    if receipt_pair:
        prior_path,current_path=receipt_pair
        prior = {r["input"]:r for s in prior_path.read_bytes().splitlines() for r in [json.loads(s)]}
        current = {r["input"]:r for s in current_path.read_bytes().splitlines() for r in [json.loads(s)]}
        pairs = [(prior[old],current[new]) for new,old in seen_earlier.items()]
        result["unchanged_input_model_parity"] = {
            "compared":len(pairs),"same_character_offsets":sum(a["chars"]==b["chars"] for a,b in pairs),
            "same_token_length":sum(a["tokens"]==b["tokens"] for a,b in pairs),
            "maximum_absolute_margin_difference":max(abs(a["margin"]-b["margin"]) for a,b in pairs)}
    return result


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--inputs",type=Path,required=True)
    p.add_argument("--tokenizer",type=Path,required=True)
    p.add_argument("--prediction-pair",nargs=2,type=Path,metavar=("PREVIOUS","CURRENT"))
    opts=p.parse_args()
    result=overlap(opts.inputs,Tokenizer.from_file(str(opts.tokenizer)),opts.prediction_pair)
    print(json.dumps(result,sort_keys=True,indent=2))
