import unittest
from witness import Layer, Invalid, Busy

class WitnessTests(unittest.TestCase):
    def test_mixed_caps_and_negative_bounds(self):
        layers = [Layer(c, 384) for c in (150, 204, 205, 222)]
        for l in layers:
            self.assertEqual(len(l.ram), l.cap)
            self.assertEqual(l.spare, l.cap)
            l.check()
        small = layers[0]
        # max-cap bound erroneously accepts 151, but this layer's legal spare is 150.
        self.assertLessEqual(151, max(l.cap for l in layers))
        small.spare = 151
        with self.assertRaisesRegex(Invalid, 'layer slot bound'): small.check()
        small.spare = 150
        small.ram[0] = 150
        with self.assertRaisesRegex(Invalid, 'slot alias'): small.check()
        small.ram[0] = 0; small.check()
        with self.assertRaises(Invalid): Layer(0, 384)
        with self.assertRaises(Invalid): Layer(384, 384)

    def test_protection_duplicate_failure_and_vacancy(self):
        l = Layer(2, 8)
        # All residents are protected even though they appear after the miss.
        self.assertEqual(l.lookup([2, 0, 1]), [('bypass',2),('hit',0),('hit',1)])
        self.assertEqual(l.lookup([2, 2]), [('reading',0),('reading',0)])
        self.assertEqual(len(l.reads), 1)
        with self.assertRaises(Busy): l.lookup([3])
        with self.assertRaises(Busy): l.close()
        l.complete(2, False)
        # Failure propagates and invalidates only the failed read, after settle.
        self.assertIsNone(l.lookup([3])); self.assertEqual(len(l.vacant), 1)
        self.assertNotIn(2, l.ram)
        self.assertEqual(l.lookup([3]), [('reading',0)])
        self.assertEqual(l.vacant, [])
        l.complete(3, True); self.assertTrue(l.await_reads()); l.check()
        self.assertIn(3, l.ram)

    def test_partial_batch_and_home_swap_lifecycle(self):
        l = Layer(3, 10); l.seed_gpu(0, 8)
        self.assertEqual(l.lookup([3, 4]), [('reading',0),('reading',1)])
        l.complete(3, True); l.complete(4, False)
        self.assertFalse(l.await_reads()); self.assertIn(3, l.ram); self.assertNotIn(4, l.ram)
        l.lookup([5]); l.complete(5, True); self.assertTrue(l.await_reads())
        old_place, old_spare = l.ram[5], l.spare
        l.claim_home(0, 5)
        with self.assertRaises(Busy): l.close()
        with self.assertRaises(Busy): l.lookup([1])
        l.land(); self.assertEqual(l.gpu[0], 5)
        self.assertEqual(l.ram[8], old_spare); self.assertEqual(l.spare, old_place)
        state = (dict(l.ram), dict(l.gpu), l.spare, list(l.stamp))
        l.forget_use(); self.assertEqual(state, (l.ram, l.gpu, l.spare, l.stamp))
        l.close()
        with self.assertRaises(Invalid): l.check()

    def test_invalid_input_no_mutation(self):
        l = Layer(2, 8); before = dict(l.ram)
        with self.assertRaises(Invalid): l.lookup([3, 8])
        self.assertEqual(l.ram, before); self.assertFalse(l.reads)
        l.vacant.append(0)
        with self.assertRaisesRegex(Invalid, 'slot alias'): l.check()

if __name__ == '__main__': unittest.main(verbosity=2)
