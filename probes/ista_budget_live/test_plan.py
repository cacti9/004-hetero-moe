"""Offline-only tests: imports the planner without accessing model or host devices."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[2] / 'scripts/basalt_budget.py'
spec = importlib.util.spec_from_file_location('budget', path)
budget = importlib.util.module_from_spec(spec)
spec.loader.exec_module(budget)


class PlanTest(unittest.TestCase):
    def test_abba(self):
        plans = [budget.plan(x) for x in ('a1', 'b1', 'b2', 'a2')]
        self.assertEqual([p['requested_budget_bytes'] for p in plans],
                         [66571993088, 61203283968, 61203283968, 66571993088])
        for p in plans:
            self.assertEqual(p['argv'][-2:], ['--resident-budget-gib', p['requested_budget_gib']])
            self.assertEqual(p['cuda_visible_devices'], budget.UUID)
            self.assertEqual((p['warmup_max_tokens'], p['held_max_tokens']), (512, 2048))
            self.assertIn('NOT AUTHORIZED OR RUNNABLE', p['status'])

    def test_unknown_label_fails(self):
        with self.assertRaises(KeyError):
            budget.plan('other')


if __name__ == '__main__':
    unittest.main()
