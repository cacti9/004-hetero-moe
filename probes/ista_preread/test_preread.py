"""T089 synthetic model, not a binding. Run: python3 -IBS probes/ista_preread/test_preread.py"""
from dataclasses import dataclass
from itertools import permutations, product
import unittest


@dataclass(frozen=True)
class State:
    # Slots hold unique IDs or None for a vacant place. No peer moves or promotions.
    slots: tuple
    stamps: tuple
    vacant: tuple = ()  # stack of slot indices


def plan(s, ids, devices=()):
    """Pure simulation of expert_tier_lookup.cpp:477-506; assumes validated IDs."""
    slots, vacant = list(s.slots), list(s.vacant)
    reads, mapped = {}, set()
    for e in ids:
        if e in devices or e in slots:
            continue
        if vacant:
            place = vacant.pop()
        else:
            victim = min((x for x in slots if x not in ids),
                         key=lambda x: (s.stamps[x], x), default=None)
            if victim is None:
                mapped.add(e)
                continue
            place = slots.index(victim)
        reads[e] = place
        slots[place] = e
    return State(tuple(slots), s.stamps, tuple(vacant)), reads, mapped


def preview(s, ids, devices=()):
    # Each allocation consumes a free or unprotected place; new arrivals are protected.
    room = len(s.vacant) + sum(e is not None and e not in ids for e in s.slots)
    cold = list(dict.fromkeys(e for e in ids if e not in devices and e not in s.slots))
    return cold[:room], set(cold[room:])


def stamp(s, ids):
    tick = max(s.stamps) + 1
    return State(s.slots, tuple(tick if i in ids else t for i, t in enumerate(s.stamps)), s.vacant)


def visit(s, ids, mirrors=(), credits=0, tt_ok=True):
    need, mapped = preview(s, ids)
    hot = stamp(s, ids)
    if need and not mapped and set(need) <= set(mirrors) and credits >= len(need):
        if tt_ok:
            return hot, [], need
        # Refill after classification without a second tick. All groups fall back together.
        settled, reads, _ = plan(hot, ids)
        return settled, list(reads), []
    filled, reads, _ = plan(s, ids)
    return stamp(filled, ids), list(reads), []


def failed(s, reads, ready):
    slots, vacant = list(s.slots), list(s.vacant)
    for e, index in reads.items():
        if e not in ready:
            slots[index] = None
            vacant.append(index)
    return State(tuple(slots), s.stamps, tuple(vacant))


class Test(unittest.TestCase):
    def test_preview(self):
        for slots in permutations([None, 0, 1, 2], 2):
            vacancies = tuple(i for i, e in enumerate(slots) if e is None)
            for heat in product(range(2), repeat=3):
                s = State(slots, heat + (0, 0), vacancies)
                for ids in product(range(5), repeat=3):  # duplicates; 4 device only
                    after, reads, mapped = plan(s, ids, {4})
                    self.assertEqual(preview(s, ids, {4}), (list(reads), mapped))
                    self.assertEqual(plan(stamp(s, ids), ids, {4}), (stamp(after, ids), reads, mapped))

    def test_atomic(self):
        s = State((1, 0), (0,) * 5)
        ids = (3, 2, 3)
        stock = visit(s, ids)
        self.assertEqual(stock[0].slots, (2, 3))  # equal stamps evict 0 first
        self.assertEqual(visit(s, ids, {3}, 2), stock)
        self.assertEqual(visit(s, ids, {2, 3}, 1), stock)
        self.assertEqual(visit(s, ids, {2, 3}, 2, False), stock)
        self.assertEqual(visit(s, ids, {2, 3}, 2), (stamp(s, ids), [], [3, 2]))
        mixed = (3, 2, 0)
        self.assertEqual(preview(s, mixed), ([3], {2}))
        self.assertEqual(visit(s, mixed, {2, 3}, 2), visit(s, mixed))

    def test_partial_read_failure(self):
        s, reads, _ = plan(State((1, 0), (0,) * 5), (3, 2))
        s = failed(s, reads, {3})
        self.assertEqual(s.slots, (None, 3))  # neither failed bytes nor evicted bytes valid
        self.assertEqual(plan(s, (4,))[0].slots, (4, 3))

    def test_displacement(self):
        s = State((0, 1), (0, 1, 0, 0))
        baseline, r, _ = visit(s, (2,))
        bypass, q, tt = visit(s, (2,), {2}, 1)
        self.assertEqual((r, q, tt), ([2], [], [2]))
        self.assertEqual(preview(baseline, (2,)), ([], set()))
        self.assertEqual(preview(bypass, (2,)), ([2], set()))
        self.assertEqual(preview(bypass, (0,)), ([], set()))  # retained victim helps instead
        self.assertEqual(visit(baseline, (2, 3))[1], [3])
        self.assertEqual(visit(bypass, (2, 3), {2}, 2)[1], [2, 3])


if __name__ == '__main__':
    unittest.main()
