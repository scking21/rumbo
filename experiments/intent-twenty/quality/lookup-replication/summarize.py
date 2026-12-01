"""Summarize paired raw clocks. Run python -B summarize.py observations.json."""
import json
import statistics
import sys
from collections import Counter
from pathlib import Path


def median(values):
    return statistics.median(list(values))


def summary(pairs, unit):
    per_pair = [p["Scan"][unit] / p["Index"][unit] for p in pairs]
    seed_ratios = {}
    for seed in {p["seed"] for p in pairs}:
        seed_ratios[seed] = median(r for p, r in zip(pairs, per_pair) if p["seed"] == seed)
    return {"scan_us": round(median(p["Scan"][unit] for p in pairs) / 1000, 4),
            "index_us": round(median(p["Index"][unit] for p in pairs) / 1000, 4),
            "median_paired_speedup": round(median(per_pair), 5),
            "min_paired_speedup": round(min(per_pair), 5), "max_paired_speedup": round(max(per_pair), 5),
            "seed_median_speedups": {str(k): round(v, 5) for k, v in sorted(seed_ratios.items())},
            "wins": sum(r > 1 for r in per_pair), "pairs": len(pairs)}


def main():
    data = json.loads(Path(sys.argv[1]).read_text())
    by_key = {}
    for pair in data["pairs"]:
        key = (pair["profile"], pair["initial_rows"], pair["scenario"], pair["requests"])
        by_key.setdefault(key, []).append(pair)
    rows = [{"profile": p, "initial": n, "scenario": s, "q": q,
             "cpu": summary(pairs, "process_ns"), "wall": summary(pairs, "wall_ns")}
            for (p,n,s,q),pairs in sorted(by_key.items())]
    checks = Counter()
    mix = Counter()
    for t in data["traces"]:
        checks.update(t["comparisons"])
        mix.update(t["warm_answers"])
    result = {"metadata": data["metadata"], "histories": len(data["traces"]), "pairs": len(data["pairs"]),
              "checks": checks, "warm_actions": mix, "rows": rows}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
