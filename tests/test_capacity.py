"""Regression tests for the independent finite-slot integer scheduler."""
from collections import deque
from itertools import combinations, permutations, product
import unittest
from unittest import mock

from rumbo import capacity
from rumbo.capacity import _gap, _list_plan, _reserve, plan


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
        # Too many bits for the two slot table; the assignment search still
        # splits (8, 4, 6, 7) from (6, 3, 6, 3, 7) and proves the finish.
        lengths = [8, 4, 6, 7, 6, 3, 6, 3, 7]
        durations = {str(i): 20_000 * n for i, n in enumerate(lengths)}
        graph = {key: [] for key in durations}
        heads = tails = dict.fromkeys(graph, 0)
        lower, rows = plan(graph, heads, tails, durations, 2)
        self.assert_feasible(graph, heads, durations, 2, lower, rows)
        self.assertEqual(lower, 500_000)
        self.assertEqual(max(r[1] for r in rows.values()), 500_000)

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

    def test_same_length_tasks_recompute_gaps_after_each_reservation(self):
        # Free slots are interchangeable. Equal candidates still take the
        # lowest numbered slot, in ID order, after each new reservation.
        names = "jihgfedcba"
        graph = {key: [] for key in names}
        starts = tails = dict.fromkeys(names, 0)
        durations = dict.fromkeys(names, 3)
        expected = {key: (i // 2 * 3, i // 2 * 3 + 3, i % 2 + 1)
                    for i, key in enumerate(sorted(names))}
        self.assertEqual(plan(graph, starts, tails, durations, 2), (15, expected))

    def test_fan_in_waits_for_latest_finish_even_if_booked_first(self):
        # Two longer jobs push both parents past their release times.
        # "a" is placed before "b" yet finishes three days later.
        graph = {"x": [], "y": [], "a": [], "b": [], "c": ["a", "b"]}
        children = {"x": [], "y": [], "a": ["c"], "b": ["c"], "c": []}
        heads = dict.fromkeys(graph, 0)
        heads["c"] = 7
        tails = {"x": 0, "y": 0, "a": 1, "b": 1, "c": 0}
        durations = {"x": 10, "y": 9, "a": 7, "b": 3, "c": 1}
        rows = _list_plan(graph, children, heads, tails, durations, 2,
                          lambda start, size, tail: (start, -size))
        self.assertEqual(rows["a"][:2], (9, 16))
        self.assertEqual(rows["b"][:2], (10, 13))
        self.assertEqual(rows["c"][:2], (16, 17))

    def test_gap_search_matches_individual_days_in_any_booking_order(self):
        # Join bookings from either side and across a hole. Retain the
        # one-day gaps while answering queries from inside a booking.
        for order in permutations([(1, 3), (3, 5), (5, 6), (7, 9)]):
            lanes = [[], [(0, 4), (6, 9)]]
            busy = [set(), {0, 1, 2, 3, 6, 7, 8}]
            for first, last in order:
                _reserve(lanes[0], first, last)
                busy[0].update(range(first, last))
                for release in range(11):
                    for length in range(1, 5):
                        expected = next((day, slot)
                                        for day in range(release, 12)
                                        for slot in (0, 1)
                                        if busy[slot].isdisjoint(range(day, day + length)))
                        self.assertEqual(_gap(lanes, release, length), expected)
            self.assertEqual(lanes[0], [(1, 6), (7, 9)])


def unit_inputs(graph, releases):
    heads, tails = {}, dict.fromkeys(graph, 0)
    for key, deps in graph.items():
        heads[key] = max([releases[key]] + [heads[p] + 1 for p in deps])
    for key in reversed(graph):
        for parent in graph[key]:
            tails[parent] = max(tails[parent], tails[key] + 1)
    return heads, tails


class ProofSearchTests(unittest.TestCase):
    """More than eight tasks: prove plans optimal within a fixed step budget."""

    assert_feasible = CapacityPlanTests.assert_feasible

    def test_independent_tasks_on_three_and_four_slots_match_all_assignments(self):
        for seed, slots in product(range(4), (3, 4)):
            names = 'ABCDEFGHIJ' if slots == 3 else 'ABCDEFGHI'
            graph = {key: [] for key in names}
            tails = dict.fromkeys(names, 0)
            heads = {key: (n * 5 + seed * 3) % 7 for n, key in enumerate(names)}
            durations = {key: 1 + (n * (seed + 3) + seed) % 9 for n, key in enumerate(names)}
            order = sorted(names, key=heads.get)

            def finish(lanes):
                free = [0] * slots
                for key, lane in zip(order, lanes):
                    free[lane] = max(free[lane], heads[key]) + durations[key]
                return max(free)

            # First task on slot one; release order on each slot is optimal.
            expected = min(finish((0,) + rest) for rest in product(range(slots), repeat=len(names) - 1))
            lower, rows = plan(graph, heads, tails, durations, slots)
            self.assert_feasible(graph, heads, durations, slots, lower, rows)
            self.assertEqual((lower, max(r[1] for r in rows.values())), (expected, expected))

    def test_unit_dependency_cases_above_eight_tasks_match_exhaustive_optimum(self):
        names = 'abcdefghijk'
        for seed in range(6):
            graph = {key: [names[j] for j in range(i) if (i * 7 + j * 3 + seed) % 5 == 0]
                     for i, key in enumerate(names)}
            releases = {key: (i * seed) % 4 for i, key in enumerate(names)}
            heads, tails = unit_inputs(graph, releases)
            durations = dict.fromkeys(graph, 1)
            for slots in (2, 3):
                expected = unit_optimum(graph, releases, slots)
                first = plan(graph, heads, tails, durations, slots)
                self.assertEqual(first, plan(graph, heads, tails, durations, slots))
                lower, rows = first
                self.assert_feasible(graph, heads, durations, slots, lower, rows)
                self.assertEqual((lower, max(r[1] for r in rows.values())), (expected, expected))

    def test_dependency_gap_is_closed_by_the_exact_search(self):
        # F after A. The list plans take 26; splitting (8, 4, 6, 7) from
        # (6, 3, 6, 3, 7) takes 25, the lower bound.
        lengths = [8, 4, 6, 7, 6, 3, 6, 3, 7]
        durations = dict(zip('ABCDEFGHI', lengths))
        graph = {key: ['A'] if key == 'F' else [] for key in durations}
        heads = dict.fromkeys(graph, 0)
        heads['F'] = 8
        tails = dict.fromkeys(graph, 0)
        tails['A'] = 3
        lower, rows = plan(graph, heads, tails, durations, 2)
        self.assert_feasible(graph, heads, durations, 2, lower, rows)
        self.assertEqual((lower, max(r[1] for r in rows.values())), (25, 25))

    def test_energetic_reasoning_raises_a_weak_bound(self):
        # Two slots: a, b and c (3, 5 and 5 days), then d (3 days) after all
        # three. The load bound says 10. In any window that ends when d must
        # start, a five day task cannot fit beside the other work, so the
        # three take 8 days and d ends no sooner than 11.
        graph = {'a': [], 'b': [], 'c': [], 'd': ['a', 'b', 'c']}
        durations = {'a': 3, 'b': 5, 'c': 5, 'd': 3}
        heads = {'a': 0, 'b': 0, 'c': 0, 'd': 5}
        tails = {'a': 3, 'b': 3, 'c': 3, 'd': 0}
        children = {'a': ['d'], 'b': ['d'], 'c': ['d'], 'd': []}
        lower = capacity._lower_bound(heads, tails, durations, 2)
        raised = capacity._shave(graph, children, heads, tails, durations, 2, lower, 99, [10**6])
        self.assertEqual((lower, raised), (10, 11))
        self.assertEqual(plan(graph, heads, tails, durations, 2)[0], 11)

    def test_an_exhausted_search_keeps_a_feasible_plan_and_a_safe_bound(self):
        names = ['t%02d' % n for n in range(30)]
        graph = {key: [names[j] for j in range(i) if (i * 11 + j * 7) % 13 == 0]
                 for i, key in enumerate(names)}
        releases = {key: (i * 5) % 9 for i, key in enumerate(names)}
        durations = {key: 1 + (i * 7) % 10 for i, key in enumerate(names)}
        heads, tails = {}, {}
        for key, deps in graph.items():
            heads[key] = max([releases[key]] + [heads[p] + durations[p] for p in deps])
        children = {key: [k for k, deps in graph.items() if key in deps] for key in graph}
        for key in reversed(names):
            tails[key] = max([0] + [tails[c] + durations[c] for c in children[key]])
        full = plan(graph, heads, tails, durations, 3)
        for steps in (0, 1, 50):
            with mock.patch.multiple(capacity, _STEPS=steps, _ROUNDS=steps, _ENERGY=steps):
                lower, rows = plan(graph, heads, tails, durations, 3)
            self.assert_feasible(graph, heads, durations, 3, lower, rows)
            self.assertLessEqual(lower, full[0])
            self.assertLessEqual(full[0], max(r[1] for r in full[1].values()))

    def test_shared_allowance_is_drawn_down_and_never_overdrawn(self):
        # Independent tasks on three slots need the assignment search.
        names = 'ABCDEFGHIJ'
        graph = {key: [] for key in names}
        tails = dict.fromkeys(names, 0)
        heads = {key: (n * 5) % 7 for n, key in enumerate(names)}
        durations = {key: 1 + (n * 3) % 9 for n, key in enumerate(names)}
        pot = capacity.allowance()
        proved, choices = capacity.plan_options(graph, heads, tails, durations, 3, pot)
        self.assertEqual(proved, max(r[1] for r in choices[0].values()))
        self.assertLess(pot[0], capacity._STEPS)
        self.assertGreaterEqual(pot[0], 0)
        empty = [0, 0]
        lower, choices = capacity.plan_options(graph, heads, tails, durations, 3, empty)
        self.assertEqual(empty, [0, 0])
        self.assert_feasible(graph, heads, durations, 3, lower, choices[0])
        self.assertLessEqual(lower, proved)
