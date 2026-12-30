"""Offline-only tests; fake device memory, guards, processes and journal records."""
import ctypes as C
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guard as g
import worker as w


class FakeCUDA:
    def __init__(self, fail=(), corrupt=None, count=1, bus=w.BDF, ident=w.UUID, host_pt=0):
        self.calls, self.buffers = [], []
        self.fail, self.corrupt = set(fail), corrupt
        self.count, self.bus, self.ident, self.host_pt = count, bus, ident, host_pt

    def call(self, sym, sig, *a):
        self.calls.append((sym, tuple(getattr(x, 'value', x) for x in a)))
        if sym in self.fail:
            raise ValueError(sym)
        if sym == 'cuDeviceGetCount':
            a[0]._obj.value = self.count
        elif sym == 'cuDeviceGetName':
            a[0].value = w.NAME.encode()
        elif sym == 'cuDeviceGetPCIBusId':
            a[0].value = self.bus.encode()
        elif sym == 'cuDeviceGetUuid_v2':
            a[0][:] = uuid.UUID(self.ident[4:]).bytes
        elif sym == 'cuDeviceGetAttribute':
            assert a[1] == 100
            a[0]._obj.value = self.host_pt
        elif sym in ('cuCtxCreate_v2', 'cuStreamCreate'):
            a[0]._obj.value = 42
        elif sym in ('cuMemHostAlloc', 'cuMemAlloc_v2'):
            buf = C.create_string_buffer(a[1])
            self.buffers.append(buf)
            a[0]._obj.value = C.addressof(buf)
        elif sym in ('cuMemcpyHtoDAsync_v2', 'cuMemcpyDtoHAsync_v2'):
            n = a[2]
            if self.corrupt == (sym, n, 'drop'):
                return
            C.memmove(a[0].value, a[1].value, n)
            if self.corrupt == (sym, n, 'last'):
                C.c_ubyte.from_address(a[0].value + n - 1).value ^= 1

    def names(self):
        return [s for s, _ in self.calls]


class Transfer(unittest.TestCase):
    def test_pass_checks_sizes_pin_and_order(self):
        c = FakeCUDA()
        p = w.transfer(c)
        self.assertEqual([r['bytes'] for r in p['copies']], list(w.SIZES))
        self.assertTrue(p['clean_close'])
        self.assertEqual(c.names().count('cuMemHostAlloc'), 2)
        h = c.names().index('cuMemcpyHtoDAsync_v2')
        self.assertEqual(c.names()[h:h+8], ['cuMemcpyHtoDAsync_v2', 'cuStreamSynchronize',
                         'cuMemcpyDtoHAsync_v2', 'cuStreamSynchronize'] * 2)
        self.assertEqual(c.names()[-6:], ['cuStreamSynchronize', 'cuMemFree_v2', 'cuMemFreeHost',
                                        'cuMemFreeHost', 'cuStreamDestroy_v2', 'cuCtxDestroy_v2'])

    def test_reject_count_bdf_uuid_pin_before_context(self):
        for kw in ({'count': 0}, {'count': 2}, {'bus': '0000:10:00.0'},
                   {'ident': 'GPU-aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'}, {'host_pt': 1}):
            with self.subTest(kw=kw):
                c = FakeCUDA(**kw)
                with self.assertRaises(ValueError):
                    w.transfer(c)
                self.assertNotIn('cuCtxCreate_v2', c.names())

    def test_lost_or_corrupt_leg_at_either_size(self):
        for direction in ('HtoD', 'DtoH'):
            for size in w.SIZES:
                for mode in ('last', 'drop'):
                    with self.subTest(direction=direction, size=size, mode=mode):
                        c = FakeCUDA(corrupt=(f'cuMemcpy{direction}Async_v2', size, mode))
                        with self.assertRaisesRegex(ValueError, 'byte mismatch'):
                            w.transfer(c)
                        self.assertEqual(c.names()[-1], 'cuCtxDestroy_v2')

    def test_alloc_failure_releases_partial_resources(self):
        c = FakeCUDA(fail=('cuMemAlloc_v2',))
        with self.assertRaisesRegex(ValueError, 'cuMemAlloc'):
            w.transfer(c)
        self.assertNotIn('cuMemFree_v2', c.names())
        self.assertEqual(c.names().count('cuMemFreeHost'), 2)
        self.assertEqual(c.names()[-1], 'cuCtxDestroy_v2')

    def test_cleanup_error_never_returns_proof(self):
        c = FakeCUDA(fail=('cuStreamSynchronize', 'cuMemFreeHost'))
        with self.assertRaisesRegex(ValueError, 'cleanup failed'):
            w.transfer(c)
        self.assertEqual(c.names().count('cuMemFreeHost'), 2)
        self.assertEqual(c.names()[-1], 'cuCtxDestroy_v2')


def record(i, msg=None):
    return g.Row(f's={"a" * 32};i={i:x};b={g.BOOT};m={i:x};t={i:x};x=1', g.BOOT,
                 'a' * 32, i, i, i, 'kernel' if msg is not None else 'journal', msg)


def as_json(r):
    d = dict(zip(('__CURSOR', '_BOOT_ID', '__SEQNUM_ID', '__SEQNUM', '__MONOTONIC_TIMESTAMP',
                  '__REALTIME_TIMESTAMP', '_TRANSPORT', 'MESSAGE'), g.astuple(r)))
    for key in ('__SEQNUM', '__MONOTONIC_TIMESTAMP', '__REALTIME_TIMESTAMP'):
        d[key] = str(d[key])
    return json.dumps(d)


class Journal(unittest.TestCase):
    def setUp(self):
        self.k = [record(1, 'NVRM: unresolved known assertion')]
        self.i = [replace(self.k[0], message=None), record(2)]
        self.b = {'kernel': [1, g.digest_rows(self.k)], 'index': [2, g.digest_rows(self.i)]}

    def test_offline_replay_retains_history_exactly(self):
        scratch = g.SCRATCH.parent
        k = g.rows((scratch / 'nvidia-triage/current-kernel.jsonl').read_text(), True, archived=True)
        i = g.rows((scratch / 'T028-audit/journal-index.jsonl').read_text())
        b = json.loads((g.HERE / 'baseline.json').read_text())
        self.assertEqual(b['kernel'], [len(k), g.digest_rows(k)])
        self.assertEqual(b['index'], [len(i), g.digest_rows(i)])
        self.assertEqual([r.key() for r in k if r.seq <= i[-1].seq], [r.key() for r in i if r.transport == 'kernel'])
        history = [r for r in k if 'mem_mapper.c:49' in r.message or 'last print repeated 11 times' in r.message]
        self.assertEqual(len(history), 10)
        self.assertEqual([(r.cursor, r.message) for r in history], [(r['cursor'], r['message']) for r in b['historical_unresolved']])

    def test_reject_gap_wrong_boot_timestamp_duplicate_json(self):
        for data in (as_json(record(2)) + '\n' + as_json(record(4)),
                     as_json(replace(record(1), boot='b'*32)), as_json(replace(record(1), mono=5)),
                     as_json(record(1)).replace('{', '{"__CURSOR": "case", ', 1)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                g.rows(data)

    def test_post_witness_and_append_only(self):
        i = self.i + [record(3)]
        self.assertEqual(g.coverage(self.k, i, self.b, 5, (self.k, self.i), i[-1]), (self.k, i))
        for k2, i2, clock, witness in ((self.k, i, 5, record(4)), (self.k, i, 1, i[-1]),
                                      (self.k, i, 60*g.SEC+10, i[-1]),
                                      ([], i, 5, i[-1]), ([replace(self.k[0], message='tampered')], i, 5, i[-1]),
                                      (self.k, i[1:], 5, i[-1])):
            with self.assertRaises(ValueError):
                g.coverage(k2, i2, self.b, clock, (self.k, self.i), witness)
        self.assertIsNone(g.witness_after(self.i[-1], i[-1:], 4, 5))
        with self.assertRaises(ValueError):
            g.witness_after(self.i[-1], [record(5)], 4, 5)

    def test_new_faults_not_historical_or_device_label_assumed(self):
        for msg in ('NVRM: GPU1 nvAssertFailedNoLog', 'NVRM: Xid (PCI:0000:01:00): 79',
                    'pcieport 0000:00:01.1: DPC: containment event', 'PM: suspend entry (deep)',
                    'nvidia 0000:01:00.0: GPU reset', 'printk: 11 messages dropped', 'AER: event'):
            r = record(3, msg)
            with self.subTest(msg=msg), self.assertRaisesRegex(ValueError, 'new fault'):
                g.coverage(self.k + [r], self.i + [replace(r, message=None)], self.b, 5)
        r = record(3, 'r8169: XID 64a')
        g.coverage(self.k + [r], self.i + [replace(r, message=None)], self.b, 5)


class Metadata(unittest.TestCase):
    def test_target_idle_rejects_holders_and_bad_identity(self):
        data = f'{w.UUID}, {w.NAME}, 0000{w.BDF}, 0, {g.DRIVER}, 1040, 1\n'
        g.idle(data, '', '0')
        for d, c in ((data, '2290'), (data.replace(w.BDF, '0000:10:00.0'), ''), (data.replace(w.UUID, 'N/A'), ''),
                     (data.replace('1040', '1000'), ''), (data.replace(', 1\n', ', 90\n'), ''), (data + data, '')):
            with self.assertRaises(ValueError):
                g.idle(d, c, '0')

    def test_aer_unavailable_malformed_or_nonzero(self):
        self.assertEqual(g.aer_device('BadTLP 0\nTOTAL_ERR_COR 0\n', 'TOTAL_ERR_COR')['BadTLP'], 0)
        for data in ('', 'TOTAL_ERR_COR 0\nBadTLP 1\n', 'TOTAL_ERR_COR unknown\n', 'TOTAL_ERR_COR 0\nTOTAL_ERR_COR 0\n'):
            with self.assertRaises(ValueError):
                g.aer_device(data, 'TOTAL_ERR_COR')

    def test_sandbox_plan_only_existing_target_nodes(self):
        cmd = g.sandbox(g.SCRATCH, {'nvidia3': None, 'nvidiactl': None, 'nvidia-uvm': None}, ['/worker'])
        binds = [cmd[j+1:j+3] for j, a in enumerate(cmd) if a == '--dev-bind']
        self.assertEqual(binds, [[f'/dev/{n}']*2 for n in ('nvidia3', 'nvidiactl', 'nvidia-uvm')])
        self.assertNotIn('/dev/dri', cmd)
        self.assertNotIn('/dev/nvidia0', cmd)
        self.assertNotIn('/dev/tenstorrent', cmd)
        self.assertEqual(cmd[cmd.index('CUDA_VISIBLE_DEVICES') + 1], w.UUID)


class Supervisor(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=g.SCRATCH)
        self.addCleanup(temp.cleanup)
        self.run = Path(temp.name)
        self.gu = Mock(run=self.run, baseline={'historical_unresolved': ['historic evidence']})
        a, b = record(1), record(2)
        self.gu.metadata.return_value = ({'id': w.UUID}, {})
        self.gu.sample.side_effect = [([], [a]), ([], [a, b])]
        self.gu.work.return_value = 0
        self.gu.wait_witness.return_value = b
        self.proof = w.transfer(FakeCUDA())
        (self.run / 'worker.stdout').write_text(json.dumps(self.proof))
        (self.run / 'worker.stderr').write_text('')

    def attempt(self):
        g.supervise(self.gu, 'MOCK-assessment', 'fake-seal')

    def rejected(self):
        with self.assertRaises((ValueError, OSError, subprocess.SubprocessError)):
            self.attempt()
        self.assertFalse((self.run / 'diagnostic.json').exists())

    def test_publishes_diagnostic_only_after_all_checks(self):
        self.attempt()
        result = json.loads((self.run / 'diagnostic.json').read_text())
        self.assertEqual(result['historical_unresolved'], ['historic evidence'])
        self.assertIn('not echo clearance', result['scope'])
        self.gu.wait_witness.assert_called_once()
        self.assertEqual(self.gu.holders.call_count, 3)

    def test_preflight_blocks_worker(self):
        self.gu.holders.side_effect = ValueError('preflight holder')
        self.rejected()
        self.gu.work.assert_not_called()

    def test_timeout_attempts_immediate_checks_even_on_holder_error(self):
        self.gu.work.side_effect = subprocess.TimeoutExpired('mock CUDA', 22)
        self.gu.holders.side_effect = [None, ValueError('immediate holder')]
        self.rejected()
        self.assertEqual(self.gu.metadata.call_args_list[-1].args, ('immediate',))
        self.assertIn('immediate holder', (self.run / 'worker-exit.json').read_text())

    def test_missing_witness_no_publication(self):
        self.gu.wait_witness.side_effect = ValueError('no natural witness')
        self.rejected()

    def test_postflight_fault_no_publication(self):
        self.gu.sample.side_effect = [([], [record(1)]), ValueError('NVRM during worker')]
        self.rejected()

    def test_malformed_worker_no_publication(self):
        self.proof['copies'][1]['readback_sha256'] = hashlib.sha256(b'corrupt').hexdigest()
        (self.run / 'worker.stdout').write_text(json.dumps(self.proof))
        self.rejected()

    def test_changed_postflight_identity_no_publication(self):
        self.gu.metadata.side_effect = [self.gu.metadata.return_value]*4 + [({'id': 'replaced'}, {})]
        self.rejected()

    def test_active_monitor_fault_kills_mock_worker(self):
        guard = g.Guard(self.run, {})
        (self.run / 'worker.stdout').unlink()
        (self.run / 'worker.stderr').unlink()
        process = Mock(pid=9999)
        process.wait.side_effect = [subprocess.TimeoutExpired('mock CUDA', 1), 9]
        process.poll.return_value = None
        with patch('guard.subprocess.Popen', return_value=process), patch('guard.os.killpg') as kill, \
             patch.object(guard, 'journal', return_value=[record(2, 'NVRM: new assertion')]):
            with self.assertRaisesRegex(ValueError, 'new fault'):
                guard.work(({'nodes': {}}, {}), [record(1, 'older')])
            kill.assert_called_once_with(9999, g.signal.SIGKILL)


if __name__ == '__main__':
    unittest.main(verbosity=2)
