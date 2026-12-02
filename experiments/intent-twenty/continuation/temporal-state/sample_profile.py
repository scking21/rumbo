"""Descriptive audit of rendered text in the four preregistered replay batches."""
import collections
import json
from run import ROOT, SELECTED, MEASURE_BASE, N
from scenarios import case, FAMILIES

def profile():
    keys = set()
    semantic = collections.Counter()
    length = collections.Counter()
    conflicts = 0
    labels = {}
    for batch in SELECTED:
        for offset in range(N):
            family = FAMILIES[offset % len(FAMILIES)]
            scope, turns, gold = case(MEASURE_BASE+batch*N+offset, family)
            key = (scope, tuple(turns))
            keys.add(key)
            if key in labels and labels[key] != gold:
                conflicts += 1
            labels[key] = gold
            length[len(turns)] += 1
            semantic[family] += 1
    by_length = dict(sorted(length.items()))
    return dict(exact_scope_and_transcript_keys=len(keys),cases=N*len(SELECTED),
                duplicate_occurrences=N*len(SELECTED)-len(keys),
                observed_conflicting_duplicates=conflicts,turns_histogram=by_length,
                families=dict(semantic),selected_batches=SELECTED)

if __name__ == '__main__':
    print(json.dumps(profile(), indent=2, sort_keys=True))
