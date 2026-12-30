"""Rebuild and verify the frozen T349 plan; emit aggregate checks only."""
import hashlib
from pathlib import Path
from probes.gsq_context.plan import build, blob, PLAN_SHA256


def main():
    plan = build()
    frozen = Path('.scratch/T349/plan.json')
    raw = frozen.read_bytes()
    assert raw == blob(plan) and hashlib.sha256(raw).hexdigest() == PLAN_SHA256
    assert frozen.stat().st_mode & 0o777 == 0o600
    assert frozen.parent.stat().st_mode & 0o777 == 0o700
    cases = plan['cases']
    assert [c['case'] for c in cases] == list(range(8))
    assert [c['split'] for c in cases] == ['train'] * 4 + ['test'] * 4
    train = [c['ids'][1:] for c in cases[:4]]
    test = [c['ids'][1:] for c in cases[4:]]
    assert len({tuple(c['ids']) for c in cases}) == 8
    for n in range(1, 7):
        def grams(rows):
            return {tuple(row[i:i+n]) for row in rows for i in range(len(row)-n+1)}
        a, b = grams(train), grams(test)
        print('n=%d train=%d test=%d shared=%d' % (n, len(a), len(b), len(a & b)))
        if n >= 3:
            assert not a & b
    prefix = max(next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
                 for a in train for b in test)
    assert prefix == 1
    print('max cross-split ordinary prefix length:', prefix)
    print('frozen hash and rebuild: verified')


if __name__ == '__main__':
    main()
