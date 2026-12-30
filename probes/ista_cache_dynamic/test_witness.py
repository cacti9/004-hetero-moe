import unittest
from witness import Cache


class Witness(unittest.TestCase):
    def arms(self):
        arms = [Cache([1, 2], [1], p) for p in ('stock', 'duplicate')]
        for c in arms:
            c.stamp.update({1: 2, 2: 1})
            self.assertEqual(c.lookup([3]), ['read'])
            c.settle_reads()
        return arms

    def test_counterfactual_harm_and_benefit(self):
        stock, dup = self.arms()
        self.assertEqual(stock.count['changed'], 1)
        self.assertEqual([s.expert for s in stock.slots], [1, 3])
        self.assertEqual([s.expert for s in dup.slots], [3, 2])
        # Both independently retire GPU copy 1 via a completed extension replacement.
        for c in (stock, dup):
            c.begin_extension(3, 1); c.land()
        self.assertEqual(stock.lookup([1]), ['ram'])
        self.assertEqual(dup.lookup([1]), ['read'])  # preference hurts
        stock, dup = self.arms()
        for c in (stock, dup):
            c.begin_extension(3, 1); c.land()
        self.assertEqual(stock.lookup([2]), ['read'])
        self.assertEqual(dup.lookup([2]), ['ram'])  # preference helps

    def test_protection_shared_and_failure(self):
        c = Cache([1, 2], [2], 'duplicate')
        self.assertEqual(c.lookup([3, 1, 2, 3]), ['fallback', 'ram', 'gpu', 'fallback'])
        self.assertEqual([s.expert for s in c.slots], [1, 2])
        c = Cache([None, 2], [2])
        self.assertEqual(c.lookup([3, 3]), ['read', 'shared'])
        self.assertEqual(c.count['shared'], 1)
        c.settle_reads(failed={3})
        self.assertIsNone(c.slots[0].expert)
        self.assertEqual(c.lookup([4]), ['read'])
        self.assertEqual(c.count['opportunities'], 0)

    def test_pending_transfer_and_home_swap(self):
        c = Cache([1, 2, None], [7], 'duplicate')
        c.begin_home_swap(1, 7, 2)
        self.assertNotIn(7, c.gpu)
        self.assertEqual(c.slots[2].state, 'reserved')
        # Adversarial victim inspection while transfer is pending: neither source nor reserve.
        self.assertEqual(c.victim(set()), 1)
        with self.assertRaises(AssertionError): c.teardown()
        c.land()
        self.assertEqual([(s.expert, s.state) for s in c.slots],
                         [(None, 'vacant'), (2, 'ready'), (7, 'ready')])
        self.assertIn(1, c.gpu)
        c.teardown()

    def test_delayed_extension_retirement(self):
        c = Cache([1, 2], [7], 'duplicate')
        c.begin_extension(1, 7)
        self.assertNotIn(7, c.gpu)
        self.assertNotIn(1, c.gpu)
        self.assertEqual(c.victim(set()), 1)
        c.land()
        self.assertIn(1, c.gpu)
        self.assertEqual(c.count['gpu_retired'], 1)
        c.teardown()

    def test_extension_vacancy_and_shadow_stability(self):
        c = Cache([1, 2], [], 'stock')
        c.begin_extension(1); c.land()
        self.assertEqual(c.count['created'], 1)
        c.stamp.update({1: 9, 2: 1})
        self.assertEqual(c.lookup([3]), ['read'])
        self.assertEqual(c.count['eligible'], 1)
        self.assertEqual(c.count['changed'], 1)
        self.assertEqual([s.expert for s in c.slots], [1, 3])
        c.teardown()

    def test_stamp_tie_and_later_gpu_hit(self):
        c = Cache([1, 2, 3], [1, 2], 'duplicate')
        self.assertEqual(c.victim(set()), 0)  # expert-ID tie break
        c.lookup([2])
        self.assertGreater(c.stamp[2], c.stamp[1])
        self.assertEqual(c.victim(set()), 0)


if __name__ == '__main__':
    unittest.main()
