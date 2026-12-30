#!/usr/bin/env python3
"""Test sealed evidence and adversarial synthetic journal fixtures (ordinary files only)."""
from copy import deepcopy
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve()
OUT = HERE.parent.parent / '.scratch/T027'
SPEC = importlib.util.spec_from_file_location('gate_reconnect_t027', HERE.with_name('gate_reconnect_t027.py'))
P = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = P
SPEC.loader.exec_module(P)
BOOT = 'a' * 32
SEQID = 'b' * 32


def record(seq, message=None, *, boot=BOOT, mono=None):
    mono = seq * 10 if mono is None else mono
    rt = 1_000_000 + mono
    cursor = f's={SEQID};i={seq:x};b={boot};m={mono:x};t={rt:x};x=1'
    return P.Row(cursor, boot, SEQID, seq, mono, rt, 'kernel' if message is not None else 'journal', message)


def encode(row, kernel):
    values = dict(zip(('__CURSOR', '_BOOT_ID', '__SEQNUM_ID', '__SEQNUM', '__MONOTONIC_TIMESTAMP',
                       '__REALTIME_TIMESTAMP', '_TRANSPORT'), map(str, row.meta)))
    if kernel:
        values['MESSAGE'] = row.message
    return json.dumps(values) + '\n'


class ReconnectTests(unittest.TestCase):
    def fixture(self, earlier='ordinary kernel message'):
        events = [message for _, message in P.LANDMARKS]
        events[8:8] = P.EXCEPTIONS[1:]
        kernel = [record(100, 'Linux version fixture'), record(102, earlier)]
        kernel += [record(103 + i, m) for i, m in enumerate(events)]
        by_message = {r.message: r for r in kernel}
        index = [replace(r, message=None) for r in kernel]
        index.insert(1, record(101))
        up = [r for r in kernel if r.message == P.LANDMARKS[2][1]]
        refs = {name: by_message[message].ref for name, message in P.LANDMARKS}
        refs['other_first_link_up'], refs['other_link_recovered'] = up[0].ref, up[1].ref
        case = {'boot_id': BOOT, 'landmarks': refs, 'exceptions': [by_message[m].ref for m in P.EXCEPTIONS],
                'index_prefix_sha256': P.digest(index, False), 'kernel_prefix_sha256': P.digest(kernel, True)}
        return case, kernel, index

    def test_synthetic_clean_history(self):
        self.assertEqual(P.validate(*self.fixture()), [])

    def test_unapproved_historical_fault_even_when_in_prefix_digest(self):
        case, kernel, index = self.fixture('pcieport 0000:18:00.0: pciehp: Timeout on hotplug command 0x0000')
        self.assertEqual(P.validate(case, kernel, index)[0][1], 'unapproved whole-boot fault')

    def test_loss_signal_even_when_in_prefix_digest(self):
        case, kernel, index = self.fixture('systemd-journald: Missed 42 kernel messages')
        self.assertEqual(P.validate(case, kernel, index)[0][1], 'journal loss signal')

    def test_replace_historical_fault_or_discovery_line_refused(self):
        case, kernel, index = self.fixture()
        kernel[1] = replace(kernel[1], message='another historical message')
        with self.assertRaisesRegex(ValueError, 'journal before recovery changed'):
            P.validate(case, kernel, index)

    def test_missing_or_ambiguous_recovery_landmark(self):
        case, kernel, index = self.fixture()
        wrong = deepcopy(case)
        wrong['landmarks']['other_link_recovered'] = wrong['landmarks']['other_first_link_up']
        with self.assertRaisesRegex(ValueError, 'landmark order'):
            P.validate(wrong, kernel, index)
        with self.assertRaisesRegex(ValueError, 'missing or changed incident landmark: end'):
            P.validate(case, kernel[:-1], index[:-1])

    def test_wrong_exception_cursor_refused(self):
        case, kernel, index = self.fixture()
        case['exceptions'][1]['cursor'] = case['exceptions'][0]['cursor']
        with self.assertRaisesRegex(ValueError, 'exception is missing, changed'):
            P.validate(case, kernel, index)

    def test_later_suspend_disappearance_fault_rediscovery(self):
        case, kernel, index = self.fixture()
        for message in ('PM: suspend entry (deep)', 'thunderbolt 0-1: device disconnected', P.EXCEPTIONS[0],
                        'pcieport 0000:00:02.2: AER: Corrected error received', P.LANDMARKS[5][1],
                        'pcieport 0000:15:00.0: bridge configuration changed', 'IOMMU fault: test',
                        'PCIe Bus Error: severity=Uncorrectable'):
            with self.subTest(message=message):
                row = record(kernel[-1].seq + 1, message)
                self.assertEqual(len(P.validate(case, kernel + [row], index + [replace(row, message=None)])), 1)

    def test_kernel_index_mismatch(self):
        case, kernel, index = self.fixture()
        with self.assertRaisesRegex(ValueError, 'journal index disagree'):
            P.validate(case, kernel[:2] + kernel[3:], index)

    def test_parser_wrong_boot_gaps_and_cursor_tamper(self):
        with tempfile.TemporaryDirectory(dir=OUT, prefix='fixture.') as directory:
            path = Path(directory) / 'records'
            for rows, reason in (([record(1), record(3)], 'sequence gap'),
                                 ([record(1, boot='c' * 32)], 'boot mismatch'),
                                 ([record(1, mono=50), record(2, mono=30)], 'monotonic ambiguity'),
                                 ([record(1), record(1)], 'sequence/monotonic ambiguity')):
                with self.subTest(reason=reason):
                    path.write_text(''.join(encode(row, False) for row in rows))
                    with self.assertRaisesRegex(ValueError, reason):
                        P.load(path, BOOT, False)
            path.write_text(encode(record(1), False).replace('"__SEQNUM": "1"', '"__SEQNUM": "2"'))
            with self.assertRaisesRegex(ValueError, 'metadata or boot mismatch'):
                P.load(path, BOOT, False)

    def test_live_identity_pinning_without_live_io(self):
        case = {'boot_id': BOOT, 'topology': {'sample': '/sys/path'}, 'target_snapshot': 'uuid target'}
        with patch.object(P, 'boot_id', return_value=('uuid', BOOT)), \
                patch.object(P, 'topology', return_value=case['topology']), \
                patch.object(P.base, 'resolve', return_value='target'):
            self.assertEqual(P.identity(case), 'uuid target')
            for field, value, reason in (('boot_id', 'c' * 32, 'live boot'), ('topology', {}, 'live target/shared'),
                                         ('target_snapshot', 'uuid replaced-node', 'identities changed')):
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                    P.identity({**case, field: value})

    def test_captured_incident_only_excuses_the_three_exact_records(self):
        case = json.loads((OUT / 'reconnect-case.json').read_text())
        kernel = P.load(OUT / 'kernel-captured.jsonl', case['boot_id'], True)
        index = P.load(OUT / 'journal-index-captured.jsonl', case['boot_id'], False)
        old = {kernel[n - 1].cursor for n, _ in P.base.journal_issues(row.message for row in kernel)}
        issues = P.validate(case, kernel, index)
        self.assertEqual({row.cursor for row, _ in issues}, old - {ref['cursor'] for ref in case['exceptions']})
        self.assertEqual(len(issues), 56)
        self.assertTrue(any('0000:18:00.0: pciehp: Timeout' in row.message for row, _ in issues))


if __name__ == '__main__':
    unittest.main(verbosity=2)
