import unittest
from itertools import product
from math import prod

import allocate as a


class AllocationTests(unittest.TestCase):
    def test_geometry_and_seed(self):
        self.assertEqual(a.IQ, (6912000,)*3 + (7649280,)*3)
        self.assertEqual(a.MX, 18800640)
        self.assertEqual(a.TT, {'2': 11059200, '4': 19906560, '8': 37601280})
        self.assertEqual(a.score(a.BASE), (88, (43683840, 0, 0, 0)))

    def test_joint_work(self):
        # Both M groups active together twice: save 2 starts.
        self.assertEqual(a.score('IIIMMI')[1][-1], 48)
        self.assertEqual(a.score('IIIMMI', True)[1][-1], 64)

    def test_product_expectation(self):
        choices = ('IM', 'M4', 'I4', '28', 'MM', 'M8')
        p = [[.3*(c == x) + .7*(c == y) for c in a.OPTIONS] for x, y in choices]
        totals = [0.] * 5
        for bits in product(range(2), repeat=6):
            mass = prod((.3, .7)[b] for b in bits)
            loss, cost = a.score(''.join(pair[b] for pair, b in zip(choices, bits)))
            for j, x in enumerate((loss,) + cost):
                totals[j] += mass*x
        loss, cost = a.expectation(p)
        for x, y in zip(totals, (loss,) + cost):
            self.assertAlmostEqual(x, y, delta=1e-6)

    def test_exact_and_rounding(self):
        for case, opt, sep, safe in [('tight', 44, 52, 52), ('middle', 27, 33, 27),
                                    ('wide', 9, 17, 16)]:
            with self.subTest(case=case):
                cap = a.limits(case)
                p = a.relax(cap)
                self.assertEqual(p, a.relax(cap))
                self.assertTrue(a.fits(a.expectation(p)[1], cap))
                rounded = a.score(a.mode(p))[1]
                self.assertFalse(a.fits(rounded, cap))
                if case == 'middle':
                    self.assertLessEqual(sum(rounded[1:3]), sum(cap[1:3]))
                    self.assertGreater(rounded[1], cap[1])
                for plan, expected in [(a.exact(cap), opt), (a.exact(cap, True), sep),
                                       (a.harden(p, cap), safe)]:
                    loss, cost = a.score(plan)
                    self.assertTrue(a.fits(cost, cap))
                    self.assertEqual(loss, expected)

    def test_infeasible(self):
        impossible = (1,) * 4
        self.assertIsNone(a.exact(impossible))
        with self.assertRaises(ValueError):
            a.relax(impossible)
        with self.assertRaises(ValueError):
            a.harden([], impossible)


if __name__ == '__main__':
    unittest.main()
