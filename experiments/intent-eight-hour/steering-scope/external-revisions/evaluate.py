"""Fit models on the official training split, score frozen models on validation."""
import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json
import re

import numpy as np
import scipy
import sklearn
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from frame import FIELDS, load, sample_key

# Broad positive mentions deliberately ignore whether the field locates or changes the event.
PATTERNS = {
    "attendees": r"attend\w*|invite\w*|guest\w*|participant\w*|join\w*|with",
    "duration": r"duration|length|long|longer|shorter|minutes?|hours?|lasts?|extend\w*|shorten\w*",
    "end": r"end\w*|finish\w*|until|wrap",
    "isAllDay": r"all[ -]day|whole day|entire day",
    "location": r"location|where|place|venue|room|office|building|restaurant|cafe|library|studio",
    "showAs": r"show as|mark\w*|busy|available|free|out of office",
    "start": r"start\w*|begin\w*|at|from|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{1,2}(?::\d{2})?\s?(?:a\.?m|p\.?m)",
    "subject": r"title\w*|subject|nam(?:e|ed|ing)|call(?:ed)?|topic|about|rename\w*",
}
RULES = {label: re.compile(r"\b(?:" + expr + r")\b", re.I) for label, expr in PATTERNS.items()}
METHODS = ("majority", "mention", "history_only", "current_only", "current_history")

def vectorize(train, test, key):
    vector = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=2,
                             sublinear_tf=True, dtype=np.float64)
    x = vector.fit_transform([getattr(r, key) for r in train])
    return x, vector.transform([getattr(r, key) for r in test])

def label_matrix(rows):
    return np.array([[f in r.target for f in FIELDS] for r in rows], dtype=bool)

def train_predict(x, xt, y):
    pred = np.zeros((xt.shape[0], len(FIELDS)), dtype=bool)
    for j in range(len(FIELDS)):
        if len(np.unique(y[:, j])) == 1:
            pred[:, j] = y[0, j]
            continue
        clf = LogisticRegression(C=4.0, solver="liblinear", max_iter=500,
                                 tol=1e-4, random_state=178)
        clf.fit(x, y[:, j])
        if clf.n_iter_.max() >= 500:
            raise RuntimeError("logistic regression did not converge")
        pred[:, j] = clf.decision_function(xt) >= 0
    return pred

def predict(train, test):
    y = label_matrix(train)
    current, current_t = vectorize(train, test, "current")
    history, history_t = vectorize(train, test, "history")
    all_sets = Counter(r.target for r in train)
    modal = min(all_sets, key=lambda s: (-all_sets[s], s))
    return {
        "majority": np.tile([f in modal for f in FIELDS], (len(test), 1)),
        "mention": np.array([[bool(RULES[f].search(r.current)) for f in FIELDS] for r in test]),
        "history_only": train_predict(history, history_t, y),
        "current_only": train_predict(current, current_t, y),
        "current_history": train_predict(hstack([current, 0.5*history], format="csr"),
                                         hstack([current_t, 0.5*history_t], format="csr"), y),
    }

def selections(rows):
    roles = np.array([r.role for r in rows])
    update = np.isin(roles, ("direct_update", "revise_update"))
    cross = np.array([bool(set(r.locator)-set(r.target)) for r in rows])
    status = np.array([r.oracle_status for r in rows])
    strata = {"all_projected": np.full(len(rows), True), "update_primary": update,
              "update_clean_oracle": update & (status == "clean"),
              "update_exception": update & (status == "exception"),
              "update_refer_unverified": update & (status == "refer_unverified"),
              "cross_scope": cross, "update_without_observed_locator_only": update & ~cross,
              "update_multiple_fields": update & np.array([len(r.target)>1 for r in rows])}
    for role in ("direct_update", "revise_update", "revise_query", "revise_unspecified"):
        strata[role] = roles == role
    return strata

def measures(y, pred):
    tp = np.count_nonzero(y & pred, axis=0)
    fp = np.count_nonzero(~y & pred, axis=0)
    fn = np.count_nonzero(y & ~pred, axis=0)
    def ratio(a, b):
        return float(a/b) if b else None
    return {"exact": int(np.all(y == pred, axis=1).sum()), "n": len(y),
            "tp": int(tp.sum()), "fp": int(fp.sum()), "fn": int(fn.sum()),
            "micro_f1": ratio(2*tp.sum(), 2*tp.sum()+fp.sum()+fn.sum()),
            "fields": {f: [int(t), int(p), int(n)] for f,t,p,n in zip(FIELDS,tp,fp,fn)}}

def paired(rows, sel, y, predictions):
    ids, inverse = np.unique([r.dialogue for r, keep in zip(rows, sel) if keep], return_inverse=True)
    if not len(ids):
        return None
    ca = np.all(predictions["current_only"][sel] == y[sel], axis=1)
    cb = np.all(predictions["current_history"][sel] == y[sel], axis=1)
    difference = np.bincount(inverse, weights=cb.astype(int)-ca.astype(int))
    sizes = np.bincount(inverse)
    rng = np.random.default_rng(214778)
    draws = []
    for _ in range(5000):
        ix = rng.integers(0, len(ids), size=len(ids))
        draws.append(difference[ix].sum()/sizes[ix].sum())
    return {"delta": float(difference.sum()/sizes.sum()),
            "interval95": np.quantile(draws, [0.025, 0.975]).tolist(),
            "history_only_wins": int((cb & ~ca).sum()), "current_only_wins": int((ca & ~cb).sum())}

def canonical_json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def run(cache, out, split):
    train, train_ids, train_desc = load(cache, "train")
    if split == "train":
        print(json.dumps(train_desc, indent=2, sort_keys=True))
        return
    test, test_ids, test_desc = load(cache, split)
    if train_ids & test_ids:
        raise ValueError("official splits share dialogue IDs")
    y = label_matrix(test)
    predictions = predict(train, test)
    summary = {"train": train_desc, "valid": test_desc, "fields": FIELDS,
               "versions": {"sklearn": sklearn.__version__, "numpy": np.__version__, "scipy": scipy.__version__},
               "strata": {}}
    strata = selections(test)
    for name, sel in strata.items():
        summary["strata"][name] = {
            "dialogues": len({r.dialogue for r, s in zip(test, sel) if s}),
            "methods": {m: measures(y[sel], predictions[m][sel]) for m in METHODS}}
        if name in ("update_primary", "cross_scope"):
            summary["strata"][name]["paired"] = paired(test, sel, y, predictions)
    loc = np.array([[f in set(r.locator)-set(r.target) for f in FIELDS] for r in test])
    summary["locator_only"] = {
        "opportunities": int(loc.sum()), "rows": int(loc.any(axis=1).sum()),
        "predicted_labels": {m: int((v & loc).sum()) for m,v in predictions.items()},
        "rows_with_any_intrusion": {m: int((v & loc).any(axis=1).sum()) for m,v in predictions.items()}}
    audit = {}
    for name in ("cross_scope", "direct_update", "revise_update", "revise_query", "revise_unspecified", "update_multiple_fields"):
        seen = set()
        audit[name] = []
        for i in sorted(np.where(strata[name])[0], key=lambda j: sample_key(test[j])):
            r = test[i]
            if r.dialogue in seen:
                continue
            seen.add(r.dialogue)
            audit[name].append([r.dialogue,r.index])
            if len(seen) == 3:
                break
    out.mkdir(parents=True, exist_ok=True)
    lines = []
    for i,r in enumerate(test):
        item = {k:v for k,v in asdict(r).items() if k not in ("current","history")}
        item["predictions"] = {m: [f for f,yes in zip(FIELDS,p[i]) if yes] for m,p in predictions.items()}
        lines.append(canonical_json(item))
    raw = ("\n".join(lines)+"\n").encode()
    (out/"validation-predictions.jsonl").write_bytes(raw)
    summary["predictions_sha256"] = sha256(raw).hexdigest()
    for file, content in (("validation-summary.json", summary), ("audit-ids.json", audit)):
        (out/file).write_text(json.dumps(content, indent=2, sort_keys=True)+"\n")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--split", choices=("train", "valid"), required=True)
    args = p.parse_args()
    run(args.cache, args.out, args.split)
