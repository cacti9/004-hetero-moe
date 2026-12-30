import sys
from pathlib import Path
from array import array
from collections import namedtuple
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check

Row = namedtuple('Row', 'position ids weights x')

class RouterTest(unittest.TestCase):
    def setUp(self):
        self.gate = np.zeros((384, 5120), dtype=np.float64)
        self.bias = -np.arange(384, dtype=np.float64) * .01
        self.x = memoryview(array('f', [1.] + [0.] * 5119))
        self.rows = [Row(i, tuple(range(6)), (0.25,) * 6, self.x) for i in range(128)]

    def runcheck(self, rows):
        with patch.object(check, '_load', return_value=(self.gate, self.bias)):
            return check.validate(rows)

    def test_valid_and_failures(self):
        self.assertEqual(self.runcheck(self.rows)['rows'], 128)
        many = [self.rows[i % 128]._replace(position=i) for i in range(1024)]
        self.assertEqual(self.runcheck(many)['rows'], 1024)
        for bad in [self.rows[:-1], [self.rows[1]] + self.rows[1:],
                    [self.rows[0]._replace(ids=(1,0,2,3,4,5))] + self.rows[1:],
                    [self.rows[0]._replace(weights=(.24,.26,.25,.25,.25,.25))] + self.rows[1:],
                    [self.rows[0]._replace(x=memoryview(array('f', [float('nan')]*5120)))] + self.rows[1:]]:
            with self.assertRaises(ValueError): self.runcheck(bad)
        self.bias[1] = -check.TIE / 2
        with self.assertRaises(ValueError): self.runcheck(self.rows)

    def test_unequal_weights_and_order(self):
        self.gate[0, 0] = 1.0
        s = np.sqrt(np.logaddexp(0, np.array([1., 0., 0., 0., 0., 0.])))
        w = tuple(1.5*s/s.sum())
        self.rows[0] = self.rows[0]._replace(weights=w)
        # Inspect just first row via a forced second-row error, ensuring first passed.
        self.rows[1] = self.rows[1]._replace(position=-1)
        with self.assertRaises(ValueError): self.runcheck(self.rows)
        self.rows = [r._replace(weights=w, position=i) for i, r in enumerate(self.rows)]
        self.assertEqual(self.runcheck(self.rows)['rows'], 128)

    def test_real_planes_only(self):
        gate, bias = check._load()
        self.assertEqual(gate.shape, (384, 5120))
        self.assertEqual(bias.shape, (384,))
        self.assertTrue(np.isfinite(gate).all() and np.isfinite(bias).all())

if __name__ == '__main__': unittest.main()
