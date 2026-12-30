#!/usr/bin/env python3
"""Offline T026 tests: ordinary files for device nodes, mock only their stat kind/rdev."""
import importlib.util
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
SPEC = importlib.util.spec_from_file_location('gate_policy_t026', SCRIPT.with_name('gate_policy_t026.py'))
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)
OUT = SCRIPT.parent.parent / '.scratch/T026'


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=OUT, prefix='fixture.')
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.dev, self.sys = root / 'dev', root / 'sys'
        self.ns = self.dev / 'tenstorrent'
        (self.ns / 'by-id').mkdir(parents=True)
        (self.dev / 'shm').mkdir()
        for name in ('class/tenstorrent', 'bus/pci/devices', 'dev/char'):
            (self.sys / name).mkdir(parents=True)
        self.link = self.ns / 'by-id' / f'blackhole-{POLICY.ASIC}'
        self.nodes = {}
        original_lstat = Path.lstat

        def fake_lstat(path):
            st = original_lstat(path)
            if path in self.nodes:
                return SimpleNamespace(st_mode=stat.S_IFCHR | 0o660, st_dev=st.st_dev,
                                       st_ino=st.st_ino, st_rdev=os.makedev(508, self.nodes[path]))
            return st

        mock = patch.object(Path, 'lstat', fake_lstat)
        mock.start()
        self.addCleanup(mock.stop)

    def device(self, index, bdf):
        node = self.ns / str(index)
        node.touch()
        self.nodes[node] = index
        pci = self.sys / 'devices' / bdf
        cls = pci / 'tenstorrent' / f'tenstorrent!{index}'
        cls.mkdir(parents=True)
        (cls / 'dev').write_text(f'508:{index}\n')
        (cls / 'device').symlink_to(pci)
        (self.sys / 'bus/pci/devices' / bdf).symlink_to(pci)
        (self.sys / 'class/tenstorrent' / cls.name).symlink_to(cls)
        (self.sys / 'dev/char' / f'508:{index}').symlink_to(cls)
        locks = [self.dev / 'shm' / name for name in POLICY.lock_names(str(index))]
        for lock in locks:
            lock.write_bytes(b'X' * 56)
        return node, cls, locks

    def topology(self, index):
        target = self.device(index, POLICY.BDF)
        self.device(1 - index, '0000:49:00.0')
        self.link.symlink_to(f'../{index}')
        return target

    def resolve(self):
        return POLICY.resolve(self.dev, self.sys).split()

    def positive(self, index):
        node, _, locks = self.topology(index)
        st = node.lstat()
        expected_node = f'{st.st_dev}:{st.st_ino}:508:{index}'
        expected_locks = [f'{p.stat().st_dev}:{p.stat().st_ino}' for p in locks]
        self.assertEqual(self.resolve(), [str(index), expected_node, *expected_locks])
        self.assertEqual(POLICY.check_node(node, self.sys, str(index)), expected_node)

    def test_normal(self):
        self.positive(0)

    def test_reversal(self):
        self.positive(1)

    def test_asic_points_to_wrong_bdf(self):
        self.topology(1)
        self.link.unlink()
        self.link.symlink_to('../0')
        with self.assertRaisesRegex(ValueError, 'reserved BDF'):
            self.resolve()

    def test_minor_mismatch(self):
        _, cls, _ = self.topology(1)
        (cls / 'dev').write_text('508:0\n')
        with self.assertRaisesRegex(ValueError, 'major/minor mismatch'):
            self.resolve()

    def test_char_reverse_mismatch(self):
        self.topology(1)
        char = self.sys / 'dev/char/508:1'
        char.unlink()
        char.symlink_to('508:0')
        with self.assertRaisesRegex(ValueError, 'reverse mapping mismatch'):
            self.resolve()

    def test_duplicate_pci_child(self):
        _, cls, _ = self.topology(1)
        (cls.parent / 'tenstorrent!2').mkdir()
        with self.assertRaisesRegex(ValueError, 'ambiguous class entries'):
            self.resolve()

    def test_absent_lock_no_fallback_to_index_zero(self):
        _, _, locks = self.topology(1)
        locks[0].unlink()
        with self.assertRaises(FileNotFoundError):
            self.resolve()

    def test_absent_asic_symlink(self):
        self.topology(1)
        self.link.unlink()
        with self.assertRaisesRegex(ValueError, 'absent or non-symlink ASIC'):
            self.resolve()

    def test_indirect_asic_link(self):
        self.topology(1)
        self.link.unlink()
        (self.ns / 'intermediary').symlink_to('1')
        self.link.symlink_to('../intermediary')
        with self.assertRaisesRegex(ValueError, 'indirect ASIC target'):
            self.resolve()

    def test_conflicting_asic_alias(self):
        self.topology(1)
        other = self.link.with_name('blackhole-A000000000000001')
        other.symlink_to('../1')
        with self.assertRaisesRegex(ValueError, 'conflicting Blackhole by-id'):
            self.resolve()

    def test_regular_node_refused(self):
        node, _, _ = self.topology(1)
        del self.nodes[node]
        with self.assertRaisesRegex(ValueError, 'direct character device'):
            self.resolve()

    def test_symlink_lock(self):
        _, _, locks = self.topology(1)
        locks[0].unlink()
        locks[0].symlink_to(locks[1])
        with self.assertRaisesRegex(ValueError, 'usable host UMD lock'):
            self.resolve()

    def test_incompatible_lock_size(self):
        _, _, locks = self.topology(1)
        locks[0].write_bytes(b'X' * 55)
        with self.assertRaisesRegex(ValueError, 'usable host UMD lock'):
            self.resolve()

    def test_hardlinked_lock(self):
        _, _, locks = self.topology(1)
        locks[0].unlink()
        locks[0].hardlink_to(locks[1])
        with self.assertRaisesRegex(ValueError, 'usable host UMD lock'):
            self.resolve()


class PolicyTests(unittest.TestCase):
    def test_normal_discovery_not_a_fault(self):
        entries = ['iommu: Default domain type: Translated',
                   'tenstorrent 0000:19:00.0: Found a Tenstorrent Blackhole device',
                   'pci 0000:19:00.0: [1e52:b140] type 00 class 0x120000 PCIe Endpoint',
                   'pci 0000:19:00.0: PME# supported from D0 D1 D3hot',
                   'pci 0000:19:00.0: BAR 0 [mem 0xd800000000-0xd81fffffff 64bit pref]: assigned',
                   'Modules linked in: cdc_acm tenstorrent(OE)']
        self.assertEqual(list(POLICY.journal_issues(entries)), [])

    def test_faults_and_unknown_target_events(self):
        entries = ['pci 0000:19:00.0: BAR 0 [mem 0xd800000000-0xd81fffffff 64bit pref]: failed',
                   'tenstorrent 0000:49:00.0: pending timeout',
                   'pcieport 0000:99:00.0: AER: Corrected error received',
                   'AMD-Vi: Event logged [IO_PAGE_FAULT domain=0x000c]',
                   'DMAR: [DMA Read NO_PASID] Request device [19:00.0] fault addr 0xf0',
                   'pcieport 0000:16:01.0: pciehp: Slot(0-1): Link Down',
                   'pcieport 0000:48:00.0: pciehp: Timeout on hotplug command 0x1038',
                   'PCIe Bus Error: severity=Uncorrectable (Fatal)',
                   'tenstorrent 0000:19:00.0: Found a Tenstorrent Blackhole device but initialization failed']
        self.assertEqual([text for _, text in POLICY.journal_issues(entries)], entries)

    def test_physical_and_logical_opening(self):
        opening = 'log | UMD | Opening local chip ids/PCIe ids: {0}/[1] and remote chip ids {} (cluster.cpp:182)'
        POLICY.check_opening([opening], '1')
        POLICY.check_opening([opening.replace('[1]', '[0]')], '0')
        for lines in ([], [opening.replace('{0}', '{1}', 1)], [opening.replace('[1]', '[0]')],
                      [opening, opening.replace('[1]', '[0]')], [opening.replace('{}', '{2}')]):
            with self.subTest(lines=lines), self.assertRaisesRegex(ValueError, 'logical/physical'):
                POLICY.check_opening(lines, '1')


if __name__ == '__main__':
    unittest.main(verbosity=2)
