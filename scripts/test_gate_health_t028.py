#!/usr/bin/env python3
"""Offline health tests using synthetic journals/sysfs and preserved read-only captures."""
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve()
OUT = HERE.parent.parent / '.scratch/T028'
SPEC = importlib.util.spec_from_file_location('gate_health_t028', HERE.with_name('gate_health_t028.py'))
H = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = H
SPEC.loader.exec_module(H)
E = H.evidence
BOOT = 'a' * 32
SEQID = 'b' * 32


def record(seq, mono, message):
    rt = 1_500_000_000_000_000 + mono
    return E.Row(f's={SEQID};i={seq:x};b={BOOT};m={mono:x};t={rt:x};x=5', BOOT, SEQID, seq, mono, rt,
                 'kernel', message)


def dump(path, rows, kernel):
    with path.open('w') as f:
        for row in rows:
            item = dict(zip(('__CURSOR', '_BOOT_ID', '__SEQNUM_ID', '__SEQNUM', '__MONOTONIC_TIMESTAMP',
                             '__REALTIME_TIMESTAMP', '_TRANSPORT'), map(str, row.meta)))
            if kernel:
                item['MESSAGE'] = row.message
            f.write(json.dumps(item) + '\n')


def fixture(old='pcieport 0000:18:00.0: pciehp: Timeout on hotplug command 0x7788 (issued 602 msec ago)'):
    messages = ['Linux version fixture', old] + [m for _, m in E.LANDMARKS]
    kernel = [record(10+i, i*1000, m) for i, m in enumerate(messages)]
    index = [replace(r, message=None) for r in kernel]
    case = {'boot_id': BOOT, 'landmarks': {name: row.ref for (name, _), row in zip(E.LANDMARKS, kernel[2:])},
            'kernel_prefix_sha256': E.digest(kernel, True), 'index_prefix_sha256': E.digest(index, False)}
    return case, kernel, index


def append(kernel, index, message, delta=920_000_000):
    row = record(index[-1].seq + 1, index[-1].mono + delta, message)
    return kernel + [row], index + [replace(row, message=None)]


class JournalTests(unittest.TestCase):
    def test_generic_recovered_old_transport_not_exact_record(self):
        case, kernel, index = fixture()
        target, end = H.recovery(case, kernel, index)
        kernel, index = append(kernel, index, '[UFW BLOCK] unrelated packet')
        H.check_coverage(kernel, index, end, index[-1].mono + H.US)
        history, blockers = H.classify(kernel, target, end)
        self.assertFalse(blockers)
        self.assertIn('0x7788', next(row.message for reason, row in history if 'transport-control' in reason))

    def test_exact_900_seconds_boundary_and_freshness(self):
        case, kernel, index = fixture()
        _, end = H.recovery(case, kernel, index)
        k, i = append(kernel, index, 'unrelated', H.QUIET_US - 1)
        with self.assertRaisesRegex(ValueError, 'fewer than 900'):
            H.check_coverage(k, i, end, i[-1].mono)
        k, i = append(kernel, index, 'unrelated', H.QUIET_US)
        H.check_coverage(k, i, end, i[-1].mono + H.FRESH_US, i[-1].mono)
        with self.assertRaisesRegex(ValueError, 'stale'):
            H.check_coverage(k, i, end, i[-1].mono + H.FRESH_US + 1)
        with self.assertRaisesRegex(ValueError, 'exit marker'):
            H.check_coverage(k, i, end, i[-1].mono, i[-1].mono + 1)
        with self.assertRaisesRegex(ValueError, 'future'):
            H.check_coverage(k, i, end, i[-1].mono - 1)

    def test_new_fault_and_power_or_topology(self):
        case, kernel, index = fixture()
        target, end = H.recovery(case, kernel, index)
        for message in ('pcieport 0000:18:00.0: pciehp: Timeout on hotplug command 0x2345 (issued 5 msec ago)',
                        'PM: suspend entry (deep)', 'thunderbolt 0-1: device disconnected',
                        'tenstorrent 0000:19:00.0: Found a Tenstorrent Blackhole device',
                        'pcieport 0000:15:00.0: ASPM: reconfiguring', 'AER: Corrected error received',
                        'AMD-Vi: Event logged [IO_PAGE_FAULT]', 'systemd-journald: Missed 100 kernel messages'):
            with self.subTest(message=message):
                k, _ = append(kernel, index, message)
                self.assertEqual(len(H.classify(k, target, end)[1]), 1)

    def test_severe_and_wrong_path_history_not_resolved(self):
        for message in ('PCIe Bus Error: severity=Uncorrectable (Fatal)', 'DMAR: [DMA Read] fault at addr 0x10',
                        'pcieport 0000:15:00.0: pciehp: Timeout on hotplug command 0x2345 (issued 1 msec ago)',
                        'tenstorrent 0000:19:00.0: firmware init unexpectedly failed'):
            with self.subTest(message=message):
                case, kernel, index = fixture(message)
                self.assertEqual(len(H.classify(kernel, *H.recovery(case, kernel, index))[1]), 1)

    def test_target_change_before_other_recovery(self):
        case, kernel, index = fixture()
        target, end = H.recovery(case, kernel, index)
        part = [replace(kernel[9], message='pcieport 0000:16:00.0: pciehp: Slot(0): Link Down')]
        self.assertEqual(len(H.classify(part, target, end)[1]), 1)

    def test_missing_anchor_and_cross_view_gap(self):
        case, kernel, index = fixture()
        with self.assertRaisesRegex(ValueError, 'missing or changed incident landmark: end'):
            H.recovery(case, kernel[:-1], index[:-1])
        with self.assertRaisesRegex(ValueError, 'journal index disagree'):
            H.recovery(case, kernel[0:2] + kernel[3:], index)
        with tempfile.TemporaryDirectory(dir=OUT) as td:
            path = Path(td) / 'index.jsonl'
            dump(path, index[:3] + index[4:], False)
            with self.assertRaisesRegex(ValueError, 'sequence gap'):
                E.load(path, BOOT, False)
            dump(path, index, False)
            with self.assertRaisesRegex(ValueError, 'boot mismatch'):
                E.load(path, 'c'*32, False)

    def test_append_only_postflight_and_static_metadata(self):
        case, kernel, index = fixture()
        k, i = append(kernel, index, 'unrelated packet')
        with tempfile.TemporaryDirectory(dir=OUT) as td:
            p = Path(td)
            dump(p / 'kernel.jsonl', kernel, True)
            dump(p / 'journal-index.jsonl', index, False)
            (p / 'sysfs-after.json').write_text('{"link": 4}')
            H.check_extension(p, k, i, case, {'link': 4})
            with self.assertRaisesRegex(ValueError, 'not an append-only extension'):
                H.check_extension(p, k[:1] + k[2:], i, case, {'link': 4})
            with self.assertRaisesRegex(ValueError, 'link or AER evidence changed'):
                H.check_extension(p, k, i, case, {'link': 1})

    def test_real_offline_captures(self):
        case = H.read_json(OUT / 'recovery.json')
        p = OUT / 'offline-observation'
        kernel = E.load(p / 'kernel.jsonl', case['boot_id'], True)
        index = E.load(p / 'journal-index.jsonl', case['boot_id'], False)
        summary = H.read_json(p / 'summary.json')
        target, end = H.recovery(case, kernel, index)
        history, blockers = H.classify(kernel, target, end)
        H.check_coverage(kernel, index, end, summary['checked_monotonic_us'])
        self.assertFalse(blockers)
        self.assertEqual(sum('transport-control' in reason for reason, _ in history), 59)
        self.assertFalse(H.metadata_blockers(H.read_json(p / 'sysfs-after.json')['links']))


class SysfsTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(dir=OUT)
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        for bdf, (speed, width) in H.PROFILE.items():
            p = self.root / 'bus/pci/devices' / bdf
            (p / 'power').mkdir(parents=True)
            for key, value in {'current_link_speed': f'{speed} GT/s PCIe', 'current_link_width': str(width),
                               'max_link_speed': '32.0 GT/s PCIe', 'max_link_width': '16',
                               'power_state': 'D0', 'power/runtime_status': 'active'}.items():
                (p / key).write_text(value + '\n')
            if bdf != '0000:00:02.2':
                for key, total in H.AER_DEVICE.items():
                    (p / key).write_text(f'RxErr 0\n{total} 0\n')
        self.target = self.root / 'bus/pci/devices/0000:19:00.0'

    def test_required_values_and_optional_counter_unavailability(self):
        links = H.link_metadata(self.root)
        self.assertIsNone(links['0000:00:02.2']['aer']['aer_dev_fatal'])
        self.assertEqual(links['0000:19:00.0']['aer']['aer_dev_fatal'], 0)
        self.assertFalse(H.metadata_blockers(links))
        (self.target / 'aer_dev_fatal').unlink()
        with self.assertRaisesRegex(ValueError, 'required AER counter unavailable'):
            H.link_metadata(self.root)

    def test_malformed_nonzero_and_inconsistent_aer(self):
        counter = self.target / 'aer_dev_correctable'
        counter.write_text('RxErr 1\nTOTAL_ERR_COR 1\n')
        self.assertEqual(H.metadata_blockers(H.link_metadata(self.root)), ['0000:19:00.0 aer_dev_correctable=1'])
        counter.write_text('RxErr 1\nTOTAL_ERR_COR 0\n')
        with self.assertRaisesRegex(ValueError, 'inconsistent with zero'):
            H.link_metadata(self.root)
        counter.write_text('not a counter\n')
        with self.assertRaisesRegex(ValueError, 'invalid or ambiguous AER'):
            H.link_metadata(self.root)

    def test_lowered_link_and_power_fail(self):
        width = self.target / 'current_link_width'
        width.write_text('1\n')
        with self.assertRaisesRegex(ValueError, 'current link differs'):
            H.link_metadata(self.root)
        width.write_text('4\n')
        (self.target / 'power_state').write_text('D3hot\n')
        with self.assertRaisesRegex(ValueError, 'not D0/active'):
            H.link_metadata(self.root)

    def test_observe_refuses_boot_topology_or_identity_change(self):
        case = {'boot_id': BOOT, 'topology': {'sample': '/sys/path'}, 'target_snapshot': 'uuid target'}
        with patch.object(E, 'boot_id', return_value=('uuid', BOOT)), \
                patch.object(E, 'topology', return_value=case['topology']), \
                patch.object(E.base, 'resolve', return_value='target'), \
                patch.object(H, 'link_metadata', return_value={}):
            self.assertEqual(H.observe(case)['target_snapshot'], 'uuid target')
            for field, value, reason in (('boot_id', 'c'*32, 'live boot'), ('topology', {}, 'PCI topology'),
                                         ('target_snapshot', 'uuid different-node', 'identity changed')):
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                    H.observe({**case, field: value})


if __name__ == '__main__':
    unittest.main(verbosity=2)
