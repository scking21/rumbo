"""scripts/eval_stats.py: interval, exact test, pass@k and e value arithmetic against known values."""
import itertools
import math
import os
import random
import subprocess
import sys
import tempfile
import json
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import eval_stats  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "rumbo", "scripts"))
import activity_stats  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "eval_summary.py")


class IntervalTests(unittest.TestCase):
    def test_wilson_matches_newcombe_1998(self):
        got = eval_stats.wilson(81, 263)
        self.assertAlmostEqual(got[0], 0.2553, places=4)
        self.assertAlmostEqual(got[1], 0.3662, places=4)
        self.assertAlmostEqual(eval_stats.wilson(0, 20)[1], 0.1611, places=4)

    def test_both_scripts_compute_the_same_session_interval(self):
        rnd = random.Random(5)
        for _ in range(200):
            cells = [(lambda n: (rnd.randint(0, n), n))(rnd.randint(1, 6)) for _ in range(rnd.randint(1, 9))]
            self.assertEqual(eval_stats.session_interval(cells), activity_stats.session_interval(cells))


class ExactTests(unittest.TestCase):
    def test_fisher_matches_the_tea_tasting_table(self):
        # Fisher's lady tasting tea: 3 of 4 right against 1 of 4; one sided p = 17/70, two sided 34/70.
        self.assertAlmostEqual(eval_stats.fisher_one_sided(1, 4, 3, 4), 17 / 70)
        self.assertAlmostEqual(eval_stats.stratified_exact([(1, 4, 3, 4)])[4], 34 / 70)

    def test_stratified_exact_matches_brute_force(self):
        cells = [(1, 3, 3, 3), (0, 2, 1, 3), (2, 2, 2, 2)]
        # Enumerate every way to deal each stratum's passes among its A and B sessions.
        dists = []
        for a, n_a, b, n_b in cells:
            sessions = n_a + n_b
            counts = {}
            for chosen in itertools.combinations(range(sessions), a + b):
                in_b = sum(1 for s in chosen if s >= n_a)
                counts[in_b] = counts.get(in_b, 0) + 1
            total = sum(counts.values())
            dists.append({x: c / total for x, c in counts.items()})
        joint = {}
        for combo in itertools.product(*[list(d.items()) for d in dists]):
            x = sum(v for v, _ in combo)
            joint[x] = joint.get(x, 0) + math.prod(p for _, p in combo)
        observed = sum(c[2] for c in cells)
        got = eval_stats.stratified_exact(cells)
        self.assertEqual(got[0], observed)
        self.assertAlmostEqual(got[2], sum(p for x, p in joint.items() if x >= observed))
        self.assertAlmostEqual(got[3], sum(p for x, p in joint.items() if x <= observed))

    def test_pass_at_k_and_pass_hat_k(self):
        self.assertAlmostEqual(eval_stats.pass_at_k(3, 10, 1), 0.3)  # Chen et al. 2021 estimator, k = 1 is the mean
        self.assertEqual(eval_stats.pass_at_k(1, 10, 10), 1.0)
        self.assertAlmostEqual(eval_stats.pass_at_k(2, 4, 2), 1 - 1 / 6)
        self.assertAlmostEqual(eval_stats.pass_hat_k(2, 4, 2), 1 / 6)
        self.assertEqual(eval_stats.pass_hat_k(2, 3, 3), 0.0)
        self.assertIsNone(eval_stats.pass_at_k(2, 2, 3))


class SequentialTests(unittest.TestCase):
    def test_wealth_by_hand(self):
        process = eval_stats.SignEProcess()
        stakes = [i / 10 for i in range(1, 10)]
        expected = [sum((1 + s) ** n for s in stakes) / 9 for n in (1, 1, 2, 3)]
        for got, want in zip([process.update(x) for x in (1, 0, 1, 1)], expected):
            self.assertAlmostEqual(got, want)
        process.update(-1)
        self.assertAlmostEqual(process.wealth, sum((1 + s) ** 3 * (1 - s) for s in stakes) / 9)
        decision, where, _, _ = eval_stats.sequential_decision([1] * 30)
        self.assertEqual((decision, where), ("B better", 8), "eight straight wins are the first wealth of 40 or more")
        self.assertEqual(eval_stats.sequential_decision([-1] * 30)[:2], ("A better", 8))
        self.assertEqual(eval_stats.sequential_decision([0] * 30)[0], None)

    def test_false_wins_stay_under_alpha_with_a_look_after_every_pair(self):
        rnd = random.Random(11)
        wins = sum(eval_stats.sequential_decision([rnd.choice((-1, 0, 1)) for _ in range(300)])[0] is not None
                   for _ in range(2000))
        self.assertLessEqual(wins / 2000, 0.05)


class CompareCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def arm(self, name, model, outcomes):
        folder = os.path.join(self.tmp.name, name)
        os.makedirs(folder)
        sessions = [{"case": "rumbo/evals/" + case, "run": run + 1, "graders": {"g": "PASS" if ok else "FAIL"}}
                    for case, results in outcomes.items() for run, ok in enumerate(results)]
        with open(os.path.join(folder, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump({"model": model, "sessions": sessions}, handle)
        return folder

    def test_compare_prints_exact_tests_stop_rule_and_pass_at_k(self):
        old = self.arm("old", "haiku", {"04": [0, 0, 0], "05": [1, 1, 0]})
        new = self.arm("new", "haiku", {"04": [1, 1, 1], "05": [1, 1, 1]})
        done = subprocess.run([sys.executable, SCRIPT, "a=" + old, "b=" + new, "--compare", "a", "b"],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("| 04 | haiku | 0/3 [0 to 56%] | 3/3 [44 to 100%] | 0.050 | 0.00 | 0.00 | 1.00 | 1.00 |",
                      done.stdout)
        self.assertIn("| 05 | haiku | 2/3 [21 to 94%] | 3/3 [44 to 100%] | 0.500 | 1.00 | 0.00 | 1.00 | 1.00 |",
                      done.stdout)
        self.assertIn("B passed 6 sessions where 4.0 were expected with no difference; one sided p 0.025 (B better)", done.stdout)
        self.assertIn("no decision after 6 pairs (4 discordant)", done.stdout)

    def test_compare_refuses_an_unknown_label(self):
        old = self.arm("old", "m", {"04": [0]})
        done = subprocess.run([sys.executable, SCRIPT, "a=" + old, "--compare", "a", "zzz"],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 2)
        self.assertIn("UNKNOWN_LABEL", done.stderr)


if __name__ == "__main__":
    unittest.main()
