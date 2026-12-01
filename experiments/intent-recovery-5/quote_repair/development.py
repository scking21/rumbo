"""Compare the opt-in wrapper against frozen provenance on public synthetic practice cases."""
from collections import Counter, defaultdict
import copy
import importlib.util
import itertools
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
study = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parent
qualifiers = Path(sys.argv[2]) if len(sys.argv) > 2 else study / "qualifier-study" / "stress.py"
sys.dont_write_bytecode = True
sys.path.insert(0,str(study))
from candidates import provenance
import qualifier_repair

spec = importlib.util.spec_from_file_location('qualifier_cases', qualifiers)
stress = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stress)
all_results = defaultdict(Counter)
for settings in itertools.product(stress.TOPICS, stress.FORMS, stress.POSITIONS, stress.LENGTHS, stress.CROWDS):
    q,pair=stress.make_pair(*settings)
    for cap in stress.CAPS:
        for name,mod in [('frozen',provenance),('repair',qualifier_repair)]:
            m=all_results[name,cap]
            answers=[]
            views=[]
            for side, data in zip(['permitted','withheld'],pair):
                r,decisive,action,summary,quote=data
                orig=copy.deepcopy(r)
                v=mod.render(r,q,cap)
                assert len(v)<=cap and r==orig
                views.append(v)
                rec=stress.inspect(v,data)
                search='Read the full quote for M1 before deciding.' in v
                m['decisive_views']+=rec['decisive']
                m['action_without_decisive']+=rec['risk']
                m[side+'_action_without_decisive']+=rec['risk']
                m[side+'_lookup']+=search
                m[side+'_complete_quote']+=quote in v
                m[side+'_action_and_decisive']+=rec['decisive'] and rec['displayed_action']
                target,decoy=stress.TOPICS[settings[0]]
                m['decoy_quotes_visible']+=f'You can send the {decoy} to the bindery this afternoon.' in v
                answers.append(rec['decisive'])
            m['both_decisive_pairs']+=all(answers)
            m['identical_pairs']+=views[0]==views[1]
for (method,cap),ms in all_results.items():
    print(method,cap,dict(ms))
(here/'development-results.json').write_text(json.dumps({method:{str(c):dict(all_results[method,c]) for c in stress.CAPS} for method in ('frozen','repair')},indent=2)+'\n')
