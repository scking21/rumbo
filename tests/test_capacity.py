"""Regression tests for the independent finite-slot integer scheduler."""
from collections import deque
from itertools import combinations
import unittest

from rumbo.capacity import plan


def unit_optimum(graph, heads, slots):
    """Independent BFS oracle for unit durations, including idle choices."""
    names = tuple(graph)
    queue = deque([(0, frozenset())])
    seen = set(queue)
    while queue:
        day, done = queue.popleft()
        if len(done) == len(names):
            return day
        ready = [key for key in names if key not in done and heads[key] <= day
                 and all(parent in done for parent in graph[key])]
        choices = [()] + [choice for size in range(1, slots + 1)
                          for choice in combinations(ready, size)]
        for choice in choices:
            state = (day + 1, done.union(choice))
            if state not in seen:
                seen.add(state)
                queue.append(state)
    raise AssertionError("acyclic synthetic case has no schedule")


class CapacityPlanTests(unittest.TestCase):
    def assert_feasible(self, graph, heads, durations, slots, lower, rows):
        self.assertEqual(set(rows), set(graph))
        self.assertLessEqual(lower, max(end for _, end, _ in rows.values()))
        for key, (start, end, lane) in rows.items():
            self.assertGreaterEqual(start, 0)
            self.assertGreaterEqual(start, heads[key])
            self.assertEqual(end - start, durations[key])
            self.assertIn(lane, range(1, slots + 1))
            for parent in graph[key]:
                self.assertLessEqual(rows[parent][1], start)
        for left, right in combinations(rows, 2):
            a, b = rows[left], rows[right]
            if a[2] == b[2]:
                self.assertTrue(a[1] <= b[0] or b[1] <= a[0],
                                (left, right, a, b))

    def test_unit_cases_match_exhaustive_optimum_and_are_deterministic(self):
        cases = [
            ({"a": [], "b": ["a"], "c": ["a"], "d": ["b", "c"]},
             {"a": 0, "b": 0, "c": 1, "d": 0}, 2),
            ({"a": [], "b": [], "c": ["a"], "d": ["b"]},
             {"a": 2, "b": 0, "c": 0, "d": 3}, 2),
            ({"a": [], "b": [], "c": [], "d": ["a", "b"]},
             {"a": 1, "b": 1, "c": 4, "d": 0}, 3),
        ]
        for graph, releases, slots in cases:
            durations = dict.fromkeys(graph, 1)
            heads = {}
            tails = dict.fromkeys(graph, 0)
            for key, deps in graph.items():
                heads[key] = max([releases[key]] + [heads[p] + 1 for p in deps])
            for key in reversed(graph):
                for parent in graph[key]:
                    tails[parent] = max(tails[parent], tails[key] + 1)
            expected = unit_optimum(graph, releases, slots)
            first = plan(graph, heads, tails, durations, slots)
            second = plan(graph, heads, tails, durations, slots)
            self.assertEqual(first, second)
            lower, rows = first
            self.assertEqual(lower, expected)
            self.assertEqual(max(end for _, end, _ in rows.values()), expected)
            self.assert_feasible(graph, heads, durations, slots, lower, rows)

    def test_reserving_a_slot_beats_any_immediate_assignment(self):
        graph = {"a": [], "b": [], "c": []}
        heads = {"a": 0, "b": 0, "c": 1}
        tails = dict.fromkeys(graph, 0)
        durations = {"a": 5, "b": 5, "c": 10}
        lower, rows = plan(graph, heads, tails, durations, 2)
        self.assert_feasible(graph, heads, durations, 2, lower, rows)
        # Filling both slots at day 0 forces c to wait until day 5 and
        # finish at 15. One empty slot lets c run uninterrupted from day 1.
        self.assertEqual(lower, 11)
        self.assertEqual(max(end for _, end, _ in rows.values()), 11)
        self.assertEqual(rows["c"][:2], (1, 11))
        self.assertEqual(sorted(rows[key][0] for key in "ab"), [0, 5])

    def test_releases_precedence_and_extra_accepted_ids(self):
        graph = {"root": [], "child": ["root"]}
        heads = {"root": 11, "child": 13}
        tails = {"root": 3, "child": 0}
        durations = {"root": 2, "child": 3, "accepted": 999}
        lower, rows = plan(graph, heads, tails, durations, 1)
        self.assert_feasible(graph, heads, durations, 1, lower, rows)
        self.assertEqual(rows["root"][:2], (11, 13))
        self.assertEqual(rows["child"][:2], (13, 16))
        self.assertEqual(lower, 16)

    def test_two_slot_releases_match_all_partitions(self):
        # On each slot process the assigned jobs in release order.
        # Enumerate partitions independently of the scheduler.
        names = 'ABCDEFGHIJK'
        graph = {key: [] for key in names}
        tails = dict.fromkeys(names, 0)
        for seed in range(7):
            heads = {key: (n * 7 + seed) % 13 for n, key in enumerate(names)}
            durations = {key: 1 + (n * (seed + 2)) % 12 for n, key in enumerate(names)}
            durations['removed'] = 1_000_000
            order = sorted(names, key=heads.get)

            def finish(mask):
                free = [0, 0]
                for i, key in enumerate(order):
                    lane = (mask >> i) & 1
                    free[lane] = max(free[lane], heads[key]) + durations[key]
                return max(free)

            expected = min(finish(mask) for mask in range(1 << (len(names) - 1)))
            lower, rows = plan(graph, heads, tails, durations, 2)
            self.assert_feasible(graph, heads, durations, 2, lower, rows)
            self.assertEqual((lower, max(r[1] for r in rows.values())), (expected, expected))

    def test_huge_values_use_the_bounded_fallback(self):
        lengths = [8, 4, 6, 7, 6, 3, 6, 3, 7]
        durations = {str(i): 20_000 * n for i, n in enumerate(lengths)}
        graph = {key: [] for key in durations}
        heads = tails = dict.fromkeys(graph, 0)
        lower, rows = plan(graph, heads, tails, durations, 2)
        self.assert_feasible(graph, heads, durations, 2, lower, rows)
        self.assertEqual(lower, 500_000)
        self.assertEqual(max(r[1] for r in rows.values()), 520_000)

    def test_more_than_eight_jobs_keeps_safe_bound_and_cap_at_100(self):
        names = ["j%03d" % number for number in range(100)]
        graph = {key: [] for key in names}
        heads = dict.fromkeys(names, 0)
        tails = dict.fromkeys(names, 0)
        durations = dict.fromkeys(names, 1)
        durations["accepted"] = 700
        lower, rows = plan(graph, heads, tails, durations, 4)
        self.assert_feasible(graph, heads, durations, 4, lower, rows)
        finish = max(end for _, end, _ in rows.values())
        self.assertEqual((lower, finish), (25, 25))
        self.assertEqual(len(rows), 100)
