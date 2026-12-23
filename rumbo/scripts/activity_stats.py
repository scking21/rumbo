"""Interval and labelling arithmetic for `record.py report`, kept apart from activity_log.py so hook runs never load it.

Every share the report prints is a few events from a few sessions. These functions say how far the true rate
could be (Wilson intervals with the session as the unit, distribution free intervals for timing quantiles) and
choose what a person should label next (a random few from every proxy group, so the labels can correct the proxy).
Standard library only.
"""
import hashlib
import math
import random

Z95 = 1.959963984540054
T975 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)
TAIL = 0.025
EXACT_ORDER_LIMIT = 2000
GROUP_NAMES = {"useful": "proxy useful", "noise": "proxy noise", "none": "no proxy verdict"}


# ------------------------------------------------------------------ intervals


def t975(df):
    """Two sided 95% Student t quantile: the table to 30 degrees of freedom, a Cornish Fisher expansion beyond."""
    if df <= len(T975):
        return T975[df - 1]
    z = Z95
    return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df * df)


def wilson(k, n, z=Z95):
    """95% Wilson score interval (low, high) for k successes of n; n may be an effective size. None when n is 0."""
    if not n or n <= 0:
        return None
    p = min(1.0, max(0.0, k / n))
    zz = z * z
    centre = (p + zz / (2 * n)) / (1 + zz / n)
    half = z * math.sqrt(p * (1 - p) / n + zz / (4 * n * n)) / (1 + zz / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def session_interval(per_session):
    """Wilson interval for a pooled share whose unit is the session: [(successes, events)] per session.

    Events of one session move together, so the events are not independent draws. The between session spread of
    the ratio estimate sets an effective size (events divided by the design effect, never more than the events);
    Wilson then runs on that size, with a t quantile. Returns (low, high, effective size) or None with no events.
    """
    cells = [(k, n) for k, n in per_session if n]
    total = sum(n for _, n in cells)
    if not total:
        return None
    share = sum(k for k, _ in cells) / total
    sessions = len(cells)
    effective = float(total)
    binomial = share * (1 - share) / total
    if sessions > 1 and binomial > 0:
        spread = sessions / (sessions - 1) * sum((k - share * n) ** 2 for k, n in cells) / (total * total)
        effective = total / max(1.0, spread / binomial)
    elif sessions == 1 and total > 1:
        effective = 1.0  # one session: nothing shows how much its events agree by chance
    # With few sessions the spread itself is uncertain: widen with Student t on sessions minus one degrees of
    # freedom (Korn and Graubard's rule for an effective size); one session falls back to an effective size of one.
    low, high = wilson(share * effective, effective, t975(sessions - 1) if sessions > 1 else Z95)
    return low, high, effective


def _binomial_cdf(n, p):
    """[P(X <= i) for i in 0..n] for X ~ Binomial(n, p), in log space so large n does not underflow."""
    if p <= 0 or p >= 1:
        return [1.0] * (n + 1) if p <= 0 else [0.0] * n + [1.0]
    log_p, log_q, base = math.log(p), math.log1p(-p), math.lgamma(n + 1)
    total, cdf = 0.0, []
    for i in range(n + 1):
        total += math.exp(base - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q)
        cdf.append(min(1.0, total))
    return cdf


def order_ranks(n, q, tail=TAIL):
    """1 based ranks (low, high) of the order statistics bounding the q quantile with 95% confidence, None if unbounded.

    Distribution free: the count of runs below the true quantile is Binomial(n, q). Above EXACT_ORDER_LIMIT runs the
    normal approximation of that count is used; its error there is far below a millisecond of timing.
    """
    if n <= 0:
        return None, None
    if n > EXACT_ORDER_LIMIT:
        spread = Z95 * math.sqrt(n * q * (1 - q))
        low, high = math.floor(n * q - spread), math.ceil(n * q + spread) + 1
        return (low if low >= 1 else None), (high if high <= n else None)
    cdf = _binomial_cdf(n, q)
    low = None
    for rank in range(1, n + 1):  # P(X(rank) > x_q) = P(Bin <= rank - 1)
        if cdf[rank - 1] <= tail:
            low = rank
        else:
            break
    high = None
    for rank in range(n, 0, -1):  # P(X(rank) < x_q) = 1 - P(Bin <= rank - 1)
        if 1 - cdf[rank - 1] <= tail:
            high = rank
        else:
            break
    return low, high


def runs_to_bound(q, tail=TAIL):
    """Fewest runs whose largest value bounds the q quantile from above with 95% confidence."""
    return math.ceil(math.log(tail) / math.log(q))


def quantile_interval(values, q):
    """(low, high) of a 95% distribution free interval for the q quantile of sorted values; None for an open side."""
    low, high = order_ranks(len(values), q)
    return (values[low - 1] if low else None), (values[high - 1] if high else None)


def timing_intervals(millis):
    """95% intervals [low, high] in ms for the median and p95 of sorted timings; None for an open side."""
    if not millis:
        return None, None
    return ([None if v is None else round(v, 1) for v in quantile_interval(millis, q)] for q in (0.5, 0.95))


def by_session(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(row["sid"], []).append(row)
    return grouped


def share_intervals(rows, outcome, kinds):
    """Per kind, the session unit interval of its share among resolved rows; also the number of sessions."""
    outcomes = {}
    for row in rows:
        if row["id"] in outcome:
            outcomes.setdefault(row["sid"], []).append(outcome[row["id"]])
    intervals = {}
    for kind in kinds:
        found = session_interval([(outs.count(kind), len(outs)) for outs in outcomes.values()])
        intervals[kind] = None if found is None else [round(found[0], 4), round(found[1], 4)]
    return intervals, len(outcomes)


# ------------------------------------------------------------------ labelling


def proxy_kind(row, outcome, unchanged_ids):
    """The proxy outcome that judges this event: an outcome name, "unchanged", "changed" or None (unresolved)."""
    if row.get("hook") == "show":
        return "unchanged" if row["id"] in unchanged_ids else "changed"
    return outcome.get(row["id"])


def proxy_group(kind, useful_outcomes, noise_outcomes):
    if kind in useful_outcomes:
        return "useful"
    if kind in noise_outcomes or kind == "unchanged":
        return "noise"
    return "none"


def stratified_share(strata):
    """Useful share over every event of a gate, from labels drawn at random inside each proxy group.

    strata: [(events, labelled, labelled useful)]. Each group's labelled useful share is weighted by the group's
    size. The interval is Wilson on the effective size that the stratified variance implies (with the finite
    population correction, and each group's share pulled half a label toward one half so a 0 of 3 group still
    counts as uncertain). None until every non empty group has a label.
    """
    total = sum(size for size, _, _ in strata)
    if not total or any(size and not labelled for size, labelled, _ in strata):
        return None
    estimate = variance = 0.0
    for size, labelled, useful in strata:
        if not size:
            continue
        weight = size / total
        estimate += weight * useful / labelled
        smoothed = (useful + 0.5) / (labelled + 1)
        correction = (size - labelled) / (size - 1) if size > 1 else 0.0
        variance += weight * weight * smoothed * (1 - smoothed) / labelled * correction
    if variance <= 0:
        return estimate, estimate, estimate
    smoothed_total = min(max(estimate, 0.5 / total), 1 - 0.5 / total)
    effective = smoothed_total * (1 - smoothed_total) / variance
    low, high = wilson(estimate * effective, effective)
    return estimate, low, high


def labelling(holds, blocks, compared_rows, unchanged_ids, outcome, label, useful_outcomes, noise_outcomes,
              per_group):
    """What to label next and what the labels say, per gate and per proxy.

    Each gate's events fall into three proxy groups: the proxy calls the event useful, calls it noise, or gives no
    verdict (an outcome with no verdict, or no outcome yet). A few unlabelled events are suggested at random from
    every group, never only from the noise group: labels from one group alone can say how often the noise proxy is
    right, but not how often the useful proxy is, nor the gate's useful share.
    """
    gates = {}
    group_of = {kind: proxy_group(kind, useful_outcomes, noise_outcomes)
                for kind in useful_outcomes + noise_outcomes + ("unchanged",)}
    for gate, rows in (("pre_write", holds), ("stop", blocks), ("show", compared_rows)):
        groups = {"useful": [], "noise": [], "none": []}
        kinds = {}
        for row in rows:
            kind = proxy_kind(row, outcome, unchanged_ids)
            group = group_of.get(kind, "none")
            groups[group].append(row["id"])
            if group != "none":
                kinds.setdefault(kind, []).append(row["id"])
        sample, strata = {}, []
        table = {"useful": {"useful": 0, "noise": 0}, "noise": {"useful": 0, "noise": 0}}
        for name, ids in groups.items():
            fresh, labels = [], []
            for key in ids:
                found = label.get(key)
                if found is None:
                    fresh.append(key)
                else:
                    labels.append(found)
            fresh.sort()
            # Seeded by the group itself: the same log suggests the same events until a label changes the group.
            random_order = random.Random(hashlib.sha256(("".join(fresh) or name).encode()).hexdigest()[:16])
            sample[name] = random_order.sample(fresh, min(per_group, len(fresh)))
            strata.append((len(ids), len(labels), labels.count("useful")))
            if name in table:
                for found in labels:
                    if found in table[name]:
                        table[name][found] += 1
        by_proxy = {}
        for kind, ids in kinds.items():
            verdict = group_of[kind]
            labels = [label[key] for key in ids if key in label]
            agree = labels.count(verdict)
            found = wilson(agree, len(labels))
            by_proxy[kind] = {"proxy": verdict, "events": len(ids), "labelled": len(labels), "agree": agree,
                              "agree_interval": None if found is None else [round(v, 4) for v in found]}
        corrected = stratified_share(strata) if gate != "show" else None
        gates[gate] = {"groups": {name: {"events": size, "labelled": labelled, "labelled_useful": useful}
                                  for name, (size, labelled, useful) in zip(groups, strata)},
                       "label_next": sample, "table": table, "by_proxy": by_proxy,
                       "corrected_useful_share": None if corrected is None else [round(v, 4) for v in corrected]}
    return gates


# ------------------------------------------------------------------ text


def pct(value):
    return "n/a" if value is None else "%d%%" % round(value * 100)


def span(interval):
    """ "[6 to 79%]" for an interval of shares; empty when there is none."""
    if not interval:
        return ""
    return " [%d to %d%%]" % (round(interval[0] * 100), round(interval[1] * 100))


def ms_span(interval, what):
    low, high = interval or (None, None)
    if low is None and high is None:
        return ""
    if high is None:
        return " (at least %s ms; bounding %s from above needs %d runs)" % (
            low, what, runs_to_bound(0.95 if what == "p95" else 0.5))
    if low is None:
        return " (at most %s ms)" % high
    return " (%s to %s)" % (low, high)


def timing_text(row):
    if row["median_ms"] is None:
        return "no timing"
    return "median %s ms%s, p95 %s ms%s" % (row["median_ms"], ms_span(row.get("median_ci_ms"), "the median"),
                                           row["p95_ms"], ms_span(row.get("p95_ci_ms"), "p95"))


def labelling_lines(labelling):
    out = []
    suggested = [(gate, item) for gate, item in labelling.items()
                 if any(item["label_next"][name] for name in item["label_next"])]
    if suggested:
        out.append("Label next, a random few from every proxy group (record.py label EVENT_ID useful|noise):")
        for gate, item in suggested:
            parts = []
            for name, ids in item["label_next"].items():
                group = item["groups"][name]
                if group["events"]:
                    parts.append("%s %d (labelled %d): %s" % (GROUP_NAMES[name], group["events"], group["labelled"],
                                                            ", ".join(ids) or "all labelled"))
            out.append("- %s: %s" % (gate, "; ".join(parts)))
    for gate, item in labelling.items():
        table = item["table"]
        if not any(table[proxy][lab] for proxy in table for lab in table[proxy]):
            continue
        out.append("%s labels against the proxy: proxy useful -> %d useful, %d noise; proxy noise -> %d useful, %d noise" %
                   (gate, table["useful"]["useful"], table["useful"]["noise"], table["noise"]["useful"],
                    table["noise"]["noise"]))
        for kind, row in item["by_proxy"].items():
            if row["labelled"]:
                out.append("  %s (calls it %s): labels agree with %d of %d%s" %
                           (kind, row["proxy"], row["agree"], row["labelled"], span(row["agree_interval"])))
        corrected = item["corrected_useful_share"]
        if corrected:
            exact = all(group["events"] == group["labelled"] for group in item["groups"].values())
            out.append("  %s useful share corrected by the labels: %s%s" %
                       (gate, pct(corrected[0]), " (every event labelled)" if exact else span(corrected[1:])))
        elif gate != "show":
            missing = [GROUP_NAMES[name] for name, group in item["groups"].items() if group["events"] and not group["labelled"]]
            out.append("  %s useful share corrected by the labels: needs a label in %s" % (gate, ", ".join(missing)))
    return out
