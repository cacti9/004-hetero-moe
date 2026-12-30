#!/usr/bin/env python3
"""Offline tests only. No host observer, hardware command, bwrap, or worker is invoked."""
import contextlib
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('guard', Path(__file__).with_name('run_host_echo_t029.py'))
g = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g)
h = g.local_import(g.POLICIES[0])
e = h.evidence
AUDIT = g.LAB / '.scratch/T028-audit'
BEFORE = g.LAB / '.scratch/T028/authorized-smoke/r1/health-preflight'
EXIT = 78_816_463_672


class Offline(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=g.OUT, prefix='test-')
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.run_dir = self.work / 'run'
        self.run_dir.mkdir()

    def test_pin_set_and_sandbox_no_broad_bind(self):
        (self.run_dir / 'tmp').mkdir()
        locks = {f'/dev/shm/{name}': [0, 0, 0, 0, 56, 1] for name in e.base.lock_names('1')}
        devices = {path: [0] * 6 for path in ('/dev/tenstorrent/1', '/dev/nvidia0', '/dev/nvidiactl', '/dev/nvidia-uvm')}
        cmd = g.make_sandbox(self.run_dir, self.work, {'devices': devices, 'locks': locks, 'tt_index': '1'})
        self.assertEqual({cmd[i + 1] for i, arg in enumerate(cmd) if arg == '--dev-bind'}, set(devices))
        self.assertEqual({cmd[i + 1] for i, arg in enumerate(cmd) if arg == '--bind'}, set(locks) | {
            str(self.run_dir), str(self.run_dir / 'tmp')})
        self.assertEqual(cmd[cmd.index('--dev') + 1], '/dev')
        for arg in ('--unshare-pid', '--unshare-net', '--disable-userns', '--die-with-parent', '--clearenv', g.GPU_UUID, g.TT_BDF):
            self.assertIn(arg, cmd)
        for arg in ('0000:49:00.0', '0000:10:00.0', '/dev/nvidia-uvm-tools', '/dev/dri', '/run', '/home'):
            self.assertNotIn(arg, cmd)
        with self.assertRaisesRegex(ValueError, 'missing read-only'):
            g.mounts_ok({'/': {'rw'}}, self.run_dir, devices, locks)

    def test_mount_policy_rejects_writable_overlay_or_device(self):
        ro = ('/', '/proc', '/sys', '/usr', '/dev', '/dev/shm', str(g.TT), str(g.PY_BASE), str(g.SELF), str(g.ADAPTER),
              '/etc/ld.so.cache', *map(str, g.PROBE_FILES))
        mounts = {**dict.fromkeys(ro, {'ro'}), str(self.run_dir): {'rw'}, '/tmp': {'rw'},
                  '/dev/nvidia0': {'rw'}, '/dev/shm/l': {'rw'}, '/dev/null': {'rw'}}
        g.mounts_ok(mounts, self.run_dir, ['/dev/nvidia0'], ['/dev/shm/l'])
        with self.assertRaises(ValueError):
            g.mounts_ok({**mounts, '/dev/nvidia1': {'rw'}}, self.run_dir, ['/dev/nvidia0'], ['/dev/shm/l'])
        with self.assertRaises(ValueError):
            g.mounts_ok({**mounts, '/dev/shm': {'rw'}}, self.run_dir, ['/dev/nvidia0'], ['/dev/shm/l'])

    def test_gpu_idle_exact_identity_and_fail_closed(self):
        good = f'{g.GPU_UUID}, {g.GPU_NAME}, 00000000:01:00.0, 2, {g.GPU_DRIVER}, 30000, 1\n'
        snap = {'gpu': {'minor': '2'}}
        for data, apps in ((good, ''), (good.replace('30000', '0'), ''), (good.replace('01:00.0', '10:00.0'), ''),
                           (good.replace('620.85.02', 'expired'), ''), (good, '123\n'), (good + good, '')):
            with patch.object(g, 'capture', side_effect=[data, apps]) as cap:
                if data == good and not apps:
                    g.gpu_idle(self.work, 'gpu', snap, 1)
                else:
                    with self.assertRaises(ValueError):
                        g.gpu_idle(self.work, 'gpu', snap, 1)
                self.assertTrue(all(call.args[0][:3] == ['nvidia-smi', '-i', g.GPU] for call in cap.call_args_list))

    def test_holder_checks_attempt_all_even_on_conflict(self):
        snap = {'tt_index': '1', 'gpu': {'minor': '2'}, 'locks': {'/dev/shm/mock': []}}
        with patch.object(g, 'read_small', return_value='999'), patch.object(g, 'capture', side_effect=['', '']), \
             patch.object(g, 'gpu_idle') as idle:
            with self.assertRaisesRegex(ValueError, 'holder/idle'):
                g.holders(self.work, 'immediate', snap, 100)
        idle.assert_called_once()
        attempted = json.loads((self.work / 'immediate-holder-checks.json').read_text())
        self.assertEqual([r['check'] for r in attempted], ['tt-kmd', 'target-fuser', 'lslocks', 'target-nvidia-smi'])
        self.assertIn('error', attempted[0])

    def test_gpu_or_tt_metadata_changes_rejected(self):
        base = {'gpu_links': {g.GPU: {'current_link_speed': '2.5', 'current_link_width': '16', 'aer': {}}},
                'devices': {'/dev/nvidia1': [1]}, 'tt': {'boot': 'a'}}
        diff = copy.deepcopy(base)
        diff['gpu_links'][g.GPU]['current_link_speed'] = '32.0'
        g.same_health(base, diff)
        for key, value in (('current_link_width', '8'), ('aer', {'correctable': 1})):
            diff = copy.deepcopy(base)
            diff['gpu_links'][g.GPU][key] = value
            with self.assertRaises(ValueError):
                g.same_health(base, diff)
        with self.assertRaises(ValueError):
            g.same_health(base, {**base, 'devices': {'/dev/nvidia1': [2]}})

    def test_real_saved_journal_delayed_witness_but_nvidia_blockers(self):
        case = h.read_json(g.CASE)
        boot = case['boot_id']
        pre_ks = e.load(BEFORE / 'kernel.jsonl', boot, True)
        pre_is = e.load(BEFORE / 'journal-index.jsonl', boot, False)
        tail_is = e.load(AUDIT / 'journal-index.jsonl', boot, False)
        witness = g.tail_witness(pre_is[-1], tail_is[len(pre_is):], EXIT, EXIT + 110 * g.US)
        self.assertEqual(witness.mono - EXIT, 16_273_901)
        self.assertEqual(witness.transport, 'kernel')
        snap = {'gpu_links': {}, 'mock': 'unchanged'}

        def saved(_cmd, path, _deadline):
            path.write_bytes((AUDIT / path.name).read_bytes())

        with patch.object(g, 'observe', return_value=snap), patch.object(g, 'capture', side_effect=saved), \
             patch.object(g, 'now_us', return_value=EXIT + 110 * g.US):
            with self.assertRaisesRegex(ValueError, 'unresolved blockers'):
                g.sample(h, case, self.work / 'health', EXIT + 111 * g.US, (snap, pre_ks, pre_is), EXIT, witness)
        faults = json.loads((self.work / 'health/blockers.json').read_text())
        self.assertEqual(len(faults), 9)
        self.assertTrue(all('nvAssertFailedNoLog' in r['message'] for r in faults))
        tail_ks = e.load(AUDIT / 'kernel.jsonl', boot, True)
        g.verify_extension(pre_ks, pre_is, tail_ks, tail_is, witness)
        with self.assertRaisesRegex(ValueError, 'witness'):
            g.verify_extension(pre_ks, pre_is, tail_ks, tail_is, pre_is[-1])
        with self.assertRaisesRegex(ValueError, 'append-only'):
            g.verify_extension(pre_ks, pre_is, tail_ks, tail_is[1:], witness)

    def test_no_coverage_and_gap_or_future_cursor(self):
        base = SimpleNamespace(boot='a', seqid='s', seq=1, mono=10)
        def row(seq, mono, boot='a'):
            return SimpleNamespace(boot=boot, seqid='s', seq=seq, mono=mono)
        self.assertIsNone(g.tail_witness(base, [], 50, 60))
        self.assertIsNone(g.tail_witness(base, [row(2, 40)], 50, 60))
        for rows in ([row(3, 55)], [row(2, 70)], [row(2, 55, 'b')], [row(2, 9)]):
            with self.assertRaisesRegex(ValueError, 'cursor successor'):
                g.tail_witness(base, rows, 50, 60)
        with patch.object(g, 'now_us', return_value=50 + g.WAIT_POST * g.US), patch.object(g, 'capture') as cap:
            with self.assertRaisesRegex(ValueError, 'deadline'):
                g.wait_index(h, {'boot_id': 'a'}, (None, [], [base]), self.work, 50)
            cap.assert_not_called()

    def test_late_nvidia_and_pcie_journal_fault_classified(self):
        self.assertTrue(g.GPU_FAULT.search('NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus.'))
        self.assertFalse(g.GPU_FAULT.search('r8169 0000:07:00.0 eth0: RTL8126A, XID 64a, IRQ 202'))
        self.assertTrue(g.GPU_PATH_EVENT.search('pcieport 0000:00:01.1: USB event'))
        self.assertFalse(g.GPU_PATH_EVENT.search('pci 0000:11:00.0: unrelated'))
        self.assertTrue(h.SEVERE.search('pcieport 0000:18:00.0: PCIe Bus Error: severity=Corrected'))

    def simulate(self, status=0, holder_fail=False, journal_fail=False, candidate_fail=False, elapsed=0):
        events = []
        snap = {'tt_index': '1', 'gpu_links': {}}
        when = 1_000_000

        def event(name, value=None, fail=False):
            def call(*_a, **_k):
                events.append(name)
                if fail:
                    raise ValueError(name)
                return value
            return call

        def holder_func(_path, phase, *_args):
            event(phase, fail=holder_fail and phase == 'immediate')()

        with contextlib.ExitStack() as ctx:
            for name, fn in {
                'workload': event('worker', status), 'holders': holder_func,
                'observe': event('metadata', snap), 'wait_index': event('journal-wait', SimpleNamespace(cursor='x'), journal_fail),
                'sample': event('final-health', (snap,), False), 'validate_candidate': event('candidate', {'raw': []}, candidate_fail),
                'now_us': lambda: when + (elapsed if 'candidate' in events else 0),
            }.items():
                ctx.enter_context(patch.object(g, name, side_effect=fn))
            kwargs = (self.work, self.run_dir, h, {}, (snap,), ['mock'], 'a' * 64, 'review-1')
            if status or holder_fail or journal_fail or candidate_fail or elapsed:
                with self.assertRaises(ValueError):
                    g.supervise(*kwargs)
            else:
                g.supervise(*kwargs)
        return events

    def test_order_and_atomic_publication(self):
        self.assertEqual(self.simulate(), ['worker', 'immediate', 'metadata', 'journal-wait', 'final-health',
                                           'final', 'metadata', 'candidate'])
        result = self.work / 'result.json'
        self.assertEqual(json.loads(result.read_text())['status'], 'validated_and_clean_exit')
        with self.assertRaises(FileExistsError):
            g.publish(self.work, {'forged': True})
        self.assertEqual(json.loads(result.read_text())['tt_bdf'], g.TT_BDF)

    def test_timeout_still_checks_holders_and_never_publishes(self):
        self.assertEqual(self.simulate(status=124), ['worker', 'immediate', 'metadata'])
        self.assertFalse((self.work / 'result.json').exists())
        self.assertEqual(json.loads((self.work / 'workload-exit.json').read_text())['status'], 124)

    def test_worker_crash_and_holder_conflict_never_poll_or_publish(self):
        self.assertEqual(self.simulate(status=-11, holder_fail=True), ['worker', 'immediate', 'metadata'])
        self.assertFalse((self.work / 'result.json').exists())
        self.assertIn('immediate', json.loads((self.work / 'workload-exit.json').read_text())['immediate_holder_error'])

    def test_journal_failure_never_publishes(self):
        self.assertEqual(self.simulate(journal_fail=True), ['worker', 'immediate', 'metadata', 'journal-wait'])
        self.assertFalse((self.work / 'result.json').exists())

    def test_malformed_candidate_never_publishes(self):
        self.assertEqual(self.simulate(candidate_fail=True)[-1], 'candidate')
        self.assertFalse((self.work / 'result.json').exists())

    def test_total_postflight_deadline_blocks_publication(self):
        self.assertEqual(self.simulate(elapsed=46 * g.US)[-1], 'candidate')
        self.assertFalse((self.work / 'result.json').exists())

    def test_candidate_raw_contract_and_symlink(self):
        from collections import Counter
        echo = g.local_import(g.PROBE / 'echo.py')
        self.assertEqual(Counter(echo.ROWS), Counter((1, 2, 4, 6, 8, 32, 128)))
        case = {'schema': 1, 'host_path': 'shared', 'warmup_per_size': g.WARMUP, 'samples_per_size': g.SAMPLES,
                'cuda_driver_api_version': 13050, 'tt_logical_id': 0,
                'quantile_method': 'nearest_rank', 'sample_columns': echo.STAGES, 'sizes': []}
        raw = [1, 0, 2, 3, 0, 4, 0, 10]
        for rows in echo.ROWS:
            case['sizes'].append({'rows': rows, 'bytes_per_leg': rows * echo.ROW_BYTES,
                                  'application_cpu_copy_calls': 0, 'application_cpu_copy_bytes': 0,
                                  'validated_trials': g.WARMUP + g.SAMPLES, 'samples_ns': [raw] * g.SAMPLES,
                                  'quantiles_ns': {stage: echo.quantiles_ns([value]) for stage, value in zip(echo.STAGES, raw)}})
        dest = self.run_dir / 'candidate.json'
        dest.write_text(json.dumps(case))
        (self.work / 'worker.log').write_text('T029 sandbox guards passed\n'
            'Opening local chip ids/PCIe ids: {0}/[1] and remote chip ids {}\n'
            f'CUDA {g.GPU}, TT {g.TT_BDF} logical ID 0; both contexts live\n'
            'T029 candidate written after explicit CUDA and TT cleanup; awaiting process exit\n'
            'native destructor finished\n')
        self.assertEqual(g.validate_candidate(self.run_dir, e.base, '1')['sample_columns'], list(echo.STAGES))
        case['sizes'][0]['quantiles_ns']['roundtrip']['p99'] += 1
        dest.write_text(json.dumps(case))
        with self.assertRaisesRegex(ValueError, 'quantiles'):
            g.validate_candidate(self.run_dir, e.base, '1')
        dest.unlink()
        dest.symlink_to(self.work / 'worker.log')
        with self.assertRaises(OSError):
            g.validate_candidate(self.run_dir, e.base, '1')

    def test_external_manifest_pin_rejects_before_observation(self):
        result = subprocess.run([sys.executable, '-IBS', str(g.SELF), 'verify', '--manifest-sha256', '0' * 64],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('manifest digest mismatch', result.stderr)
        self.assertFalse((g.OUT / 'authorized-once').exists())


if __name__ == '__main__':
    unittest.main()
