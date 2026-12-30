from dataclasses import replace
import subprocess
import unittest

from bridge import batch, launch, r, unpack


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = r.pin('sample', 'block', 'I')
        cls.proc = launch(cls.p)
        cls.child = unpack(cls.proc)

    def test_pairs_and_phase_accounting(self):
        arms = ('step-stock', 'step-stock', 'step-stock', 'shadow-I', 'shadow-I', 'I', 'I', 'F', 'F', 'MSE')
        plan = tuple(r.pin(f'n{i}', f'b{i//2}', arm) for i, arm in enumerate(arms))
        results = batch(plan)
        self.assertEqual(len(results), len(plan))
        for arm, result in zip(arms, results):
            self.assertEqual([v['rows'] for v in result.values()], [25, 1, 2])
            self.assertEqual([v['matched'] for v in result.values()], [31, 3, 5])
            self.assertEqual(result['prefix']['owners'], dict(main=25, cpu=2, reading=4))
            totals = {name: sum(v[name] for v in result.values()) for name in
                      ('opportunities', 'groups', 'visits', 'touched_rows', 'matched', 'computed',
                       'applied', 'completed_reference')}
            applied = 39 if arm in ('I', 'F', 'MSE') else 0
            self.assertEqual(totals, dict(opportunities=6720, groups=18, visits=14, touched_rows=28,
                                          matched=39, computed=0 if arm=='step-stock' else 39,
                                          applied=applied, completed_reference=applied))

    def test_poison_and_no_partial_commit(self):
        for fault in ('cancel', 'provider', 'deferred', 'join', 'reader', 'pointer', 'launch', 'sum', 'sync', 'drain'):
            with self.subTest(fault=fault):
                proc = launch(self.p, fault)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stderr.count(b'\nS '), 7 if fault=='drain' else 1)
                self.assertNotIn(b'\nE ', proc.stderr)
                with self.assertRaises(r.Invalid):
                    unpack(proc)
                # Even a forged zero exit cannot make this prefix a whole observation.
                proc.returncode = 0
                with self.assertRaises(r.Invalid):
                    unpack(proc)

    def test_semantic_corruption_resealed(self):
        # Raw changes are made BEFORE the bridge seals the fixture. Exact verifier
        # failures distinguish field validation from a mere stale digest check.
        for idx, field, value, why in ((1, 5, '0', 'step incomplete'), (2, 1, '2', 'layer identity'),
                                      (2, 3, '0', 'matched mask'), (2, 4, '0', 'computed mask'),
                                      (2, 5, '0', 'applied mask'), (2, 6, '0', 'join or sum failure'),
                                      (2, 7, '0', 'join or sum failure'),
                                      (2, -1, '100/main/ref:46', 'pointer or destination'),
                                      (2, -1, '100/reading/ref:47', 'split group'),
                                      (2, 8, '1/main/device:0', 'duplicate id'),
                                      (-1, 1, 'cap', 'terminal'), (-1, 2, '0', 'terminal')):
            with self.subTest(why=why, field=field):
                lines = self.proc.stderr.decode().splitlines()
                tokens = lines[idx].split()
                tokens[field] = value
                lines[idx] = ' '.join(tokens)
                proc = subprocess.CompletedProcess([], 0, self.proc.stdout, ('\n'.join(lines)+'\n').encode())
                with self.assertRaisesRegex(r.Invalid, why):
                    r.verify(self.p, unpack(proc))

    def test_transcript_and_framing(self):
        raw, out = self.proc.stderr, self.proc.stdout
        for evidence, text in ((raw + b'E eos 1 26 3 321 322 2\n', out), (raw[:-1], out),
                               (raw, out + b'T 2\n'), (raw, out.replace(b'321', b'322')),
                               (raw, out[:-4]), (raw, b'T 321\nnoise\n'),
                               (raw.replace(b'\nS 2 ', b'\nS 1 '), out),
                               (raw.replace(b'sample', b'other'), out)):
            with self.assertRaises(r.Invalid):
                r.verify(self.p, unpack(subprocess.CompletedProcess([], 0, text, evidence)))

    def test_replay_and_completion(self):
        c, p = self.child, self.p
        second = r.pin('other', 'block', 'F')
        with self.assertRaises(r.Invalid):
            r.paired((p, second), (c, c))
        with self.assertRaises(r.Invalid):
            r.paired((p, p), (c, c))
        for bad in [replace(c, timed_out=True), replace(c, exit_code=1),
                    replace(c, final=replace(c.final, cancelled=True)),
                    replace(c, final=replace(c.final, ledger_hash='bad')),
                    replace(c, steps=c.steps+(c.steps[-1],))]:
            with self.assertRaises(r.Invalid):
                r.verify(p, bad)


if __name__ == '__main__':
    unittest.main()
