import itertools
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from scheduler import Layer, Scheduler, N, K, MAIN, RECORD, span, check_budget, compute

RANK = tuple(range(N))
PLAN = (Layer(RANK, 353), Layer(RANK[::-1], 151), Layer(RANK, 0))


def window(n=3, ids=(0, 31, 32, 1, 2, 3)):
    routes = [[(ids[(k+t) % K], (k+1+t)/32) for k in range(K)] for t in range(n)]
    return routes, [[t+1, -2*t] for t in range(n)], [[7, t-3] for t in range(n)]


def oracle(l, data):
    routes, inputs, shared = data
    return tuple(tuple(sum((N*l + e + 1)*w for e, w in top)*x + a
                       for x, a in zip(row, add))
                 for top, row, add in zip(routes, inputs, shared))


def reply(j, bias=0):
    return compute(j, N*j.layer + j.expert + 1 + bias)


class Contract(unittest.TestCase):
    def setUp(self):
        d = HERE.parents[1] / '.scratch' / 'T128'
        d.mkdir(parents=True, exist_ok=True)
        self.f = tempfile.TemporaryFile(dir=d, buffering=0)
        self.addCleanup(self.f.close)
        for i in range(N * len(PLAN)):
            self.f.write(RECORD.pack(i+1))
        self.s = Scheduler(PLAN, self.f)

    def test_homes_and_budget(self):
        self.assertEqual([p.cap for p in PLAN], [0, 202, 222])
        for l, p in enumerate(PLAN):
            self.assertEqual(len(self.s.slabs[l]), RECORD.size * (p.cap+1))
            owners = [p.home(e) for e in p.rank]
            self.assertEqual(owners, ['main']*MAIN + ['ram']*p.cap + ['tt']*p.tt +
                             ['file']*(N-MAIN-p.cap-p.tt))
        for k in (-1, 130, 354):
            with self.assertRaises(ValueError):
                Layer(RANK, k)
        with self.assertRaises(ValueError):
            Layer((0,)*N, 353)
        self.assertEqual(Layer(RANK, 130, 223).cap, 223)
        plan = [PLAN[0]]*6 + [PLAN[-1]]*34
        sizes = [span(p.cap) for p in plan]
        self.assertEqual(check_budget(plan, sizes), 9_198_108_672)
        with self.assertRaises(ValueError):
            check_budget(plan, sizes, extras=1)
        with self.assertRaises(ValueError):
            check_budget(plan, sizes[:6] + [span(257)]*34)
        with self.assertRaises(ValueError):
            check_budget(plan, sizes[::-1])  # same total, wrong layers

    def test_rows_order_shared_and_snapshot(self):
        s = self.s
        for n in range(1, 9):
            data = window(n, (383, 230, 0, 1, 200, 2))
            expected = oracle(1, data)
            jobs = s.begin(1, *data, n*100)
            self.assertEqual([j.expert for j in jobs], [0, 1, 2])
            self.assertTrue(all(len(j.rows) == n for j in jobs))
            data[1][0][0] = data[2][0][0] = 999
            data[0][0][0] = (4, -1)
            for j in reversed(jobs):
                self.assertTrue(s.complete(j, reply(j), n*100-1))
            s.drain(s.epoch)
            self.assertEqual(s.join(s.epoch, n*100), expected)
            with self.assertRaises(RuntimeError):
                s.join(s.epoch, n*100)
        self.assertEqual((s.reads, s.releases), (0, 8))

    def test_remote_payload_wins_once(self):
        s = self.s
        data = window(8)
        a, b = s.begin(0, *data, 5)
        self.assertTrue(s.complete(b, reply(b, 10), 1))
        self.assertTrue(s.complete(a, reply(a, 10), 2))
        self.assertFalse(s.complete(a, reply(a, 99), 3))
        expected = window(8, (0, 41, 42, 1, 2, 3))
        self.assertEqual(s.join(s.epoch, 5), oracle(0, expected))
        self.assertEqual(s.reads, 0)

    def test_exhaustion_and_max_fanout(self):
        data = window(8)
        for t, top in enumerate(data[0]):
            for k in range(K):
                top[k] = (31 + K*t + k, (k+1)/8)
        for credits in (0, 47, 48):
            s = Scheduler(PLAN, self.f, credits)
            sizes = [len(a) for a in s.slabs]
            jobs = s.begin(0, *data, 4)
            self.assertEqual(len(jobs), 48 if credits == 48 else 0)
            for j in jobs:
                s.complete(j, reply(j), 2)
            self.assertEqual(s.join(s.epoch, 3), oracle(0, data))
            self.assertEqual(s.reads, 48 - len(jobs))
            self.assertEqual([len(a) for a in s.slabs], sizes)

    def test_file_is_source_and_fault_is_terminal(self):
        s = self.s
        data = window(8)
        self.f.seek(32*RECORD.size)
        self.f.write(RECORD.pack(99))
        s.begin(0, *data, 0)
        out = s.join(s.epoch, 0)
        expected = window(8, (0, 31, 98, 1, 2, 3))
        self.assertEqual(out, oracle(0, expected))
        self.assertEqual(s.reads, 2)
        self.f.truncate(33*RECORD.size-1)
        s.begin(0, *data, 0)
        with self.assertRaises(OSError):
            s.join(s.epoch, 0)
        self.assertEqual((s.releases, s.reads), (2, 3))
        with self.assertRaises(RuntimeError):
            s.begin(0, *data, 0)

    def test_quarantine_aba(self):
        s = self.s
        data = window()
        a, b = s.begin(0, *data, 5)
        with self.assertRaises(RuntimeError):
            s.begin(0, *data, 5)
        s.complete(a, reply(a, 10), 4)
        self.assertIsNone(s.join(a.epoch, 4))
        self.assertFalse(s.complete(b, reply(b), 5))  # tie goes to timeout
        self.assertEqual(s.join(a.epoch, 5), oracle(0, data))
        self.assertFalse(s.begin(0, *data, 10))  # no lease
        self.assertEqual(s.join(s.epoch, 6), oracle(0, data))
        self.assertEqual(s.reads, 4)
        s.drain(a.epoch)
        jobs = s.begin(0, *data, 10)
        self.assertEqual(len(jobs), 2)
        s.drain(a.epoch)
        self.assertEqual(s.lease, s.epoch)
        self.assertFalse(s.complete(a, reply(a, 100), 7))
        for j in jobs:
            s.complete(j, reply(j), 8)
        self.assertEqual(s.join(s.epoch, 8), oracle(0, data))
        self.assertEqual(s.reads, 4)

    def test_invalid_or_duplicate_discards_whole_batch(self):
        s = self.s
        data = window()
        for case in range(7):
            a, b = s.begin(0, *data, 10)
            s.complete(a, reply(a, 100), 1)
            j, rows = [(a, reply(a)), (replace(b, layer=1), reply(b)), (b, None),
                       (b, reply(b)[:-1]), (b, reply(b)[::-1]),
                       (b, reply(b, float('nan'))), (b, [(r,(1,)) for r,_ in b.rows])][case]
            self.assertFalse(s.complete(j, rows, 1))
            s.drain(s.epoch)
            self.assertEqual(s.join(s.epoch, 1), oracle(0, data))
            self.assertEqual(s.reads, (case+1)*2)

    def test_reject_before_reserve_and_native_only(self):
        s = self.s
        for n, ids in [(0, RANK), (9, RANK), (1, [0]*6), (2, [-1]+list(RANK)), (1, [N]+list(RANK))]:
            with self.assertRaises(ValueError):
                s.begin(0, *window(n, ids), 4)
        with self.assertRaises(ValueError):
            s.begin(2, *window(), 4)
        self.assertEqual(s.epoch, 0)
        data = window(2, RANK)
        self.assertFalse(s.begin(0, *data, 4))
        self.assertEqual(s.join(s.epoch, 1), oracle(0, data))
        self.assertIsNone(s.lease)

    def test_races(self):
        data = window()
        for events in itertools.permutations('ABDTJ'):
            s = Scheduler(PLAN, self.f)
            a, b = s.begin(0, *data, 3)
            out = None
            for ev in events:
                if ev in 'AB':
                    j = a if ev == 'A' else b
                    s.complete(j, reply(j), s.clock)
                elif ev == 'D':
                    s.drain(s.epoch)
                elif ev == 'T':
                    s.tick(3)
                elif ev == 'J':
                    out = s.join(s.epoch, s.clock)
            if out is None:
                out = s.join(s.epoch, s.clock)
            success = max(map(events.index, 'AB')) < min(map(events.index, 'DT'))
            self.assertEqual(out, oracle(0, data), events)
            self.assertEqual((s.releases, s.reads, s.lease), (1, 0 if success else 2, None), events)


if __name__ == '__main__':
    unittest.main(verbosity=2)
