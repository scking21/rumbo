"""Small sample statistics for scripts/eval_summary.py, standard library only.

wilson(k, n)                    95% Wilson score interval for a share
session_interval(cells)         Wilson interval for a pooled share whose unit is the session
fisher_one_sided(a, n, b, m)    exact P(B passes at least b) given the cell margins (B better)
stratified_exact(cells)         exact conditional test across strata (each case and model), one and two sided
pass_at_k(c, n, k)              chance that at least one of k sessions drawn from n passes (unbiased estimator)
pass_hat_k(c, n, k)             chance that all k drawn sessions pass (pass^k)
SignEProcess                    anytime valid betting e value on discordant pairs; stop when it reaches 1/alpha
"""
import math

Z95 = 1.959963984540054
T975 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def t975(df):
    """Two sided 95% Student t quantile: the table to 30 degrees of freedom, a Cornish Fisher expansion beyond."""
    if df <= len(T975):
        return T975[df - 1]
    z = Z95
    return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df * df)


def wilson(k, n, z=Z95):
    """95% Wilson score interval (low, high) for k of n; n may be an effective size. None when n is 0."""
    if not n or n <= 0:
        return None
    p = min(1.0, max(0.0, k / n))
    zz = z * z
    centre = (p + zz / (2 * n)) / (1 + zz / n)
    half = z * math.sqrt(p * (1 - p) / n + zz / (4 * n * n)) / (1 + zz / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def session_interval(cells):
    """Same rule as activity_log.session_interval: cells are (passes, gradings) per session."""
    cells = [(k, n) for k, n in cells if n]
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
        effective = 1.0
    # With few sessions the spread itself is uncertain: widen with Student t on sessions minus one degrees of
    # freedom (Korn and Graubard's rule for an effective size); one session falls back to an effective size of one.
    low, high = wilson(share * effective, effective, t975(sessions - 1) if sessions > 1 else Z95)
    return low, high, effective


def _hypergeometric(total_pass, n_a, n_b):
    """{b: P(B gets b of the passes)} when total_pass passes are dealt at random to n_a A and n_b B sessions."""
    whole = math.comb(n_a + n_b, total_pass)
    low, high = max(0, total_pass - n_a), min(n_b, total_pass)
    return {b: math.comb(n_b, b) * math.comb(n_a, total_pass - b) / whole for b in range(low, high + 1)}


def fisher_one_sided(a, n_a, b, n_b):
    """Exact one sided p that B is better: P(B passes >= b | margins). a of n_a A sessions, b of n_b B sessions passed."""
    dist = _hypergeometric(a + b, n_a, n_b)
    return min(1.0, sum(p for x, p in dist.items() if x >= b))


def stratified_exact(cells):
    """Exact conditional test of 'B passes more often than A' within strata, combined across strata.

    cells: [(a, n_a, b, n_b)] per stratum (one case on one model). Within each stratum the passes are dealt at
    random between the arms under the null; the distribution of B's total passes is the convolution of the strata's
    hypergeometric distributions (Zelen's exact test, the exact form of Cochran Mantel Haenszel). Strata where every
    session passed or every session failed carry no information and drop out by themselves.
    Returns (B passes, expected under null, one sided p for B better, one sided p for A better, two sided p).
    """
    dist = {0: 1.0}
    observed = 0
    for a, n_a, b, n_b in cells:
        step = _hypergeometric(a + b, n_a, n_b)
        merged = {}
        for x, p in dist.items():
            for y, q in step.items():
                merged[x + y] = merged.get(x + y, 0.0) + p * q
        dist = merged
        observed += b
    expected = sum(x * p for x, p in dist.items())
    upper = min(1.0, sum(p for x, p in dist.items() if x >= observed))
    lower = min(1.0, sum(p for x, p in dist.items() if x <= observed))
    point = dist.get(observed, 0.0)
    two = min(1.0, sum(p for p in dist.values() if p <= point * (1 + 1e-9)))
    return observed, expected, upper, lower, two


def pass_at_k(c, n, k):
    """1 - C(n - c, k) / C(n, k): chance at least one of k sessions passes; None when n < k."""
    if n < k or k < 1:
        return None
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def pass_hat_k(c, n, k):
    """C(c, k) / C(n, k): chance all k sessions pass (pass^k); None when n < k."""
    if n < k or k < 1:
        return None
    return math.comb(c, k) / math.comb(n, k)


class SignEProcess:
    """Test martingale for 'B wins more discordant pairs than A', valid at every look.

    Feed one paired outcome at a time: +1 when only B passed, -1 when only A passed, 0 when both did the same (no
    information, the wealth is unchanged). The wealth is the average of nine fixed bets that stake a fraction
    0.1, 0.2, ..., 0.9 of their own wealth on B at every discordant pair (a mixture, so no tuning is needed and a
    large effect is caught fast while a small one is still caught). Under 'no difference' each discordant pair is a
    fair coin, so every bet and their average are nonnegative martingales and, by Ville's inequality, the wealth ever
    reaches 1/alpha with chance at most alpha, however often one looks and whenever one stops.
    """

    GRID = tuple(i / 10 for i in range(1, 10))

    def __init__(self):
        self.bets = [1.0] * len(self.GRID)
        self.wealth = 1.0
        self.pairs = 0
        self.discordant = 0

    def update(self, outcome):
        self.pairs += 1
        if outcome:
            sign = 1 if outcome > 0 else -1
            self.bets = [bet * (1 + stake * sign) for bet, stake in zip(self.bets, self.GRID)]
            self.wealth = sum(self.bets) / len(self.bets)
            self.discordant += 1
        return self.wealth


def sequential_decision(outcomes, alpha=0.05):
    """Run both one sided e processes (B better, A better) at alpha / 2 each over paired outcomes in their order.

    Returns (decision, pair index where it was reached or None, e value for B, e value for A); the decision is
    "B better", "A better" or None. Stopping at the first crossing keeps the chance of a false win at or below alpha.
    """
    threshold = 2 / alpha
    for_b, for_a = SignEProcess(), SignEProcess()
    for index, outcome in enumerate(outcomes, 1):
        for_b.update(outcome)
        for_a.update(-outcome)
        if for_b.wealth >= threshold:
            return "B better", index, for_b.wealth, for_a.wealth
        if for_a.wealth >= threshold:
            return "A better", index, for_b.wealth, for_a.wealth
    return None, None, for_b.wealth, for_a.wealth
