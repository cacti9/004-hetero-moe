"""Synthetic exhaustive oracle and leakage tests; no private inputs."""
import itertools
import numpy as np
from allocate import allocate

rng = np.random.default_rng(342)
keys = np.array([rng.choice(9, 6, replace=False) for _ in range(12)])
low = rng.normal(size=(12, 6, 7))
high = rng.normal(size=(12, 6, 7)) * .2
out = allocate(keys, low, high)
universe = sorted(set(keys[:8].flat))
choices = list(itertools.combinations(universe, 3))
def evaluate(choice, lo, hi):
    return sum(np.square(np.stack([high[r, s] if keys[r, s] in choice else low[r, s] for s in range(6)]).sum(axis=0)).sum() for r in range(lo, hi))
expected = min(evaluate(c, 0, 8) for c in choices)
assert np.isclose(out['policies']['joint']['joint_sse_train'], expected)
def diagonal(choice):
    return sum(np.square(high[r, s] if keys[r, s] in choice else low[r, s]).sum() for r in range(8) for s in range(6))
assert np.isclose(out['policies']['diagonal']['diagonal_sse_train'], min(map(diagonal, choices)))
frequency = tuple(sorted(sorted(universe, key=lambda k: (-int((keys[:8] == k).sum()), k))[:3]))
assert np.isclose(out['policies']['frequency']['joint_sse_train'], evaluate(frequency, 0, 8))
# Perturb only test data: all three locked choices and their train metrics unchanged.
changed = high.copy(); changed[8:] += 100
again = allocate(keys, low, changed)
for name in out['policies']:
    for field in ('joint_sse_train', 'diagonal_sse_train', 'train_slots_covered', 'test_slots_covered'):
        assert out['policies'][name][field] == again['policies'][name][field]
assert out['feasible_choices'] == len(choices)
assert out['train_experts'] == len(universe)
try:
    allocate(keys, low, high, budget=2)
except ValueError:
    pass
else:
    raise AssertionError('accepted wrong budget')
print('synthetic exhaustive oracle and train-only lock: passed')
