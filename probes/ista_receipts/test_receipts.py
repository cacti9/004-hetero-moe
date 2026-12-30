"""Invented producers and adversarial checks. No engine integration."""
from dataclasses import replace
import unittest

from receipts import (ARMS, Child, Completion, Invalid, Layer, Step, digest, ledger,
                      paired, pin, verify)


def emit_layer(il, width, mode, seq, hits, nonce):
    ids, owners, ptrs = [], [], []
    match = 0
    for t in range(width):
        route = list(range(6))
        if hits and il == 0:
            route[5] = 100
            if seq % 2 and t == 0:
                route[2] = 101
        if hits and il == 39 and t == width-1:
            route[0] = 102
        for e in route:
            r = len(ids)
            ids.append(e)
            owner = {101: 'cpu', 102: 'reading'}.get(e, 'main')
            owners.append(owner)
            bank = {'main': 'device', 'cpu': 'host', 'reading': 'host'}[owner]
            if e >= 100:
                match |= 1 << r
                if mode not in ('shadow-I', 'step-stock'):
                    bank = 'ref'
            ptrs.append(f'{bank}:{r}')
    return Layer(nonce, seq, il, tuple(ids), tuple(owners), match, 0 if mode == 'step-stock' else match,
                 0 if mode in ('shadow-I', 'step-stock') else match, tuple(ptrs), True, True)


def mock(p, out=(321, 322, 2), hits=True):
    steps = []
    seq = 0
    tokens = tuple(range(1000, 1026)) + out[:-1]
    for start, width in [(0, 8), (8, 8), (16, 8), (24, 1)] + [(25+j, 1) for j in range(len(out))]:
        seq += 1
        phase = 'prefix' if start < 25 else ('last_prompt' if start == 25 else 'generation')
        pick = None if start < 25 else out[start-25]
        layers = tuple(emit_layer(il, width, p.arm, seq, hits, p.nonce) for il in range(40))
        steps.append(Step(p.nonce, seq, phase, start, tokens[start:start+width], pick, layers, True))
    f = Completion(p.nonce, 'eos', False, True, True, 26, len(out), digest(out), ledger(p, steps))
    return Child(p, tuple(steps), f, out, 0, False)


def mutate(c, index=0, layer_no=None, **changes):
    # Reseal to test semantic invariants, not merely stale ledger detection.
    steps = list(c.steps)
    s = steps[index]
    if layer_no is not None:
        layers = list(s.layers)
        layers[layer_no] = replace(layers[layer_no], **changes)
        changes = dict(layers=tuple(layers))
    steps[index] = replace(s, **changes)
    return replace(c, steps=tuple(steps), final=replace(c.final, ledger_hash=ledger(c.observed, steps)))


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = tuple(pin(str(i), 'block-' + str(i//2), a) for i, a in enumerate(
            ('step-stock', 'step-stock', 'step-stock', 'shadow-I', 'shadow-I', 'I', 'I', 'F', 'F', 'MSE')))
        cls.children = tuple(map(mock, cls.plan))
        cls.p, cls.c = cls.plan[-1], cls.children[-1]

    def rejects(self, c):
        with self.assertRaises(Invalid):
            verify(self.p, c)

    def test_all_arms(self):
        rows = paired(self.plan, self.children)
        self.assertEqual(set(p.arm for p in self.plan), set(ARMS))
        for p, stats in zip(self.plan, rows):
            self.assertEqual([v['rows'] for v in stats.values()], [25, 1, 2])
            self.assertEqual([v['matched'] for v in stats.values()], [31, 3, 5])
            self.assertEqual(stats['prefix']['per_key'], [25, 2, 4])
            self.assertEqual(stats['prefix']['owners'], {'main': 25, 'cpu': 2, 'reading': 4})
            for name, total in [('rows', 28), ('opportunities', 6720), ('matched', 39), ('groups', 18),
                                ('visits', 14), ('touched_rows', 28),
                                ('computed', 0 if p.arm == 'step-stock' else 39),
                                ('applied', 39 if p.arm in ('I', 'F', 'MSE') else 0),
                                ('completed_reference', 39 if p.arm in ('I', 'F', 'MSE') else 0)]:
                self.assertEqual(sum(v[name] for v in stats.values()), total)

    def test_different_answers_and_no_exposure(self):
        rows = paired(self.plan[-2:], (self.children[-2], mock(self.p, (432, 2), False)))
        self.assertEqual(rows[1]['generation']['rows'], 1)
        self.assertEqual(sum(v['matched'] for v in rows[1].values()), 0)

    def test_batch_identity(self):
        a, b = self.plan[-2:]
        x, y = self.children[-2:]
        d = pin('other', 'wrong-pair', 'I')
        e = pin('unique', a.pair, 'I')
        f = pin('unique2', a.pair, 'F')
        for plan, obs in [((a,b), (y,x)), ((a,b), (x,)), ((a,b), (x,y,y)), ((a,a), (x,x)),
                          ((a,d), (x,mock(d))), ((a,b,e,f), (x,y,mock(e),mock(f)))]:
            with self.assertRaises(Invalid):
                paired(plan, obs)

    def test_stale_evidence(self):
        for field in self.p.__dataclass_fields__:
            self.rejects(replace(self.c, observed=replace(self.p, **{field:'stale'})))
        self.rejects(replace(self.c, final=self.children[-2].final))
        for change in [dict(nonce='stale'), dict(seq=2), dict(pos=8), dict(phase='generation'),
                       dict(inputs=(123,)*8), dict(pick=321), dict(layers=self.c.steps[0].layers[:-1])]:
            self.rejects(mutate(self.c, **change))
        self.rejects(mutate(self.c, -1, pick=5))
        self.rejects(mutate(self.c, -1, inputs=(321,)))

    def test_routes_and_pointers(self):
        first = self.c.steps[0].layers[0]
        for change in [dict(layer=1), dict(seq=2), dict(nonce='old'), dict(ids=(384,)+first.ids[1:]), dict(ids=(1,)+first.ids[1:]),
                       dict(owners=first.owners[:-1]+('cpu',)), dict(matched=0), dict(computed=0),
                       dict(applied=0), dict(applied=True), dict(applied=first.applied | 1<<48),
                       dict(pointers=first.pointers[:-1]+('device:47',)),
                       dict(pointers=first.pointers[:-1]+('ref:46',)),
                       dict(pointers=('ref:0',)+first.pointers[1:])]:
            self.rejects(mutate(self.c, layer_no=0, **change))
        for i in (0, 3):
            with self.assertRaises(Invalid):
                verify(self.plan[i], mutate(self.children[i], layer_no=0, applied=first.matched, pointers=first.pointers))
        with self.assertRaises(Invalid):
            verify(self.plan[3], mutate(self.children[3], layer_no=0, computed=0))

    def test_cancellation_and_join(self):
        self.rejects(replace(self.c, steps=self.c.steps[:1]))
        self.rejects(mutate(self.c, layer_no=0, joined=False))
        self.rejects(mutate(self.c, -1, 39, launched=False))
        self.rejects(mutate(self.c, -1, synced=False))
        for changes in [dict(cancelled=True), dict(drained=False), dict(reason='length'), dict(visible=False),
                        dict(n_prompt=8), dict(n_output=4), dict(ledger_hash='stale'), dict(output_hash='stale')]:
            self.rejects(replace(self.c, final=replace(self.c.final, **changes)))
        for changes in [dict(exit_code=1), dict(exit_code=False), dict(timed_out=True), dict(final=None),
                        dict(stdout_ids=(321, 2)), dict(stdout_ids=(321, 322, 5))]:
            self.rejects(replace(self.c, **changes))

    def test_eos_and_limits(self):
        for out in [(2,), (321, 2, 2), (321, 400), (-1, 2), (4096, 2), (321,)*64+(2,)]:
            self.rejects(mock(self.p, out))


if __name__ == '__main__':
    unittest.main()
