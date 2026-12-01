"""Rebuild masked full-dialogue packets. Upstream text goes to the private directory."""
import argparse
import hashlib
import json
import random
from pathlib import Path
from sampling import candidates, load_source

SEED = 311994710
ARMS = ("ordinary", "precision")


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def rendered(value):
    return (json.dumps(value, indent=2, ensure_ascii=False,sort_keys=True)+"\n").encode()


def make(data, prompts):
    universe=candidates(data)
    assert len(universe)==59
    selected=universe[32:]
    assert len(selected)==len({r[0] for r in selected})==27
    assert not {r[0] for r in selected}&{r[0] for r in universe[:32]}
    allocation=list(range(len(selected)))
    random.Random(f"{SEED}:allocation").shuffle(allocation)
    panels=[allocation[:14],allocation[14:]]
    for n, panel in enumerate(panels):
        random.Random(f"{SEED}:order:{n}").shuffle(panel)
    first_arms=list(ARMS)
    random.Random(f"{SEED}:arms").shuffle(first_arms)
    packets={}
    cases={}
    for panel_id, panel in enumerate(panels):
        arm_order=first_arms if panel_id==0 else list(reversed(first_arms))
        for arm_id, arm in enumerate(arm_order):
            desk=f"desk-{2*panel_id+arm_id+1:02d}"
            shown=[]
            for position, index in enumerate(panel,1):
                doc,model,sentence_index,claim=selected[index]
                key=f"x{index+33:02d}"
                shown_id="u"+sha_bytes(f"{SEED}|{key}|{arm}".encode())[:12]
                assert shown_id not in cases
                turns=data[doc]["utterances"]
                shown.append({"id":shown_id,"claim":claim,"dialogue":[{"turn":i,"text":t} for i,t in enumerate(turns,1)]})
                cases[shown_id]={"case":key,"dialogue":doc,"model":model,"sentence_index":sentence_index,
                                 "desk":desk,"position":position,"arm":arm,"n_turns":len(turns)}
            packets[desk]={"task":prompts[arm],"response_format":prompts["response"],"cases":shown}
    return packets,cases


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("source",type=Path)
    parser.add_argument("private",type=Path)
    parser.add_argument("index",type=Path)
    args=parser.parse_args()
    args.private.mkdir(parents=True,exist_ok=True)
    prompts=json.loads(Path(__file__).with_name("prompts.json").read_text())
    packets,cases=make(load_source(args.source),prompts)
    for desk,packet in packets.items():
        with (args.private/(desk+".json")).open("xb") as out:
            out.write(rendered(packet))
    with args.index.open("xb") as out:
        out.write(rendered(cases))

if __name__=="__main__":
    main()
