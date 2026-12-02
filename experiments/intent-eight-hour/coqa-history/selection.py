"""Frozen question-cue routing and confidence-budget tie handling."""
import math


def route_to_history(row):
    return row["third_person_form"]


def rank_key(row, high):
    score=row["confidence"]
    return (-score if high else score,row["stable_id"])


def fit_at_k(rows,k,high):
    if not 0 <= k <= len(rows):
        raise ValueError("Invalid coverage target")
    if k==0:
        return None
    sorted_rows=sorted(rows,key=lambda r:rank_key(r,high))
    return list(rank_key(sorted_rows[k-1],high))


def selected(row,cutoff,high):
    return cutoff is not None and rank_key(row,high)<=tuple(cutoff)


def retained_count(n):
    return math.floor(.8*n)


def stable_turn_id(story_id,turn_id):
    import hashlib
    return hashlib.sha256((story_id+"|"+str(turn_id)).encode("utf-8")).hexdigest()
