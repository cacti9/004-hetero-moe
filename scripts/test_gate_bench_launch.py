#!/usr/bin/env python3
"""Offline tests only: no journalctl, sysfs, /dev, mount helper, or benchmark ELF."""
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('gate_bench_launch', Path(__file__).with_name('gate_bench_launch.py'))
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)
lab = Path(__file__).resolve().parents[1]
work = lab / '.scratch/gate-launch'
old = lab / '.scratch/T028/authorized-smoke/r1'
audit = lab / '.scratch/T028-audit'
evidence = bench.evidence
case = bench.health.read_json(lab / '.scratch/T028/recovery.json')
marker = 78816463672


def fake_benchmark_log():
    # Keep observed UMD/mount/Metal envelope; the benchmark milestones and all timings are synthetic.
    log = (old / 'device.log').read_text().splitlines()
    envelope = [line for line in log if any(s in line for s in ('Mount check passed:', 'Opening local chip ids/',
                'TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0', 'using regular pages;', 'Unknown motherboard',
                'No Physical Grouping Descriptor file found', 'Closing devices in cluster completed.',
                'Cluster destructor completed.'))]
    stdout = ['RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0', 'live grid verified: 11x10 (cores=72, ranges=2)']
    for stage in ('BF16 control', 'BFP2_B'):
        stdout.append(f'{stage}: program constructed (cores=72, ranges=2, fp32_dest_acc_en=1, math_fidelity=HiFi4)')
        for phase in ('pre', 'post'):
            stdout += [f'{stage} {phase} readback_us=1.2e+03',
                       f'{phase} relative_l2=0.0016669 max_abs=0.0151 nonfinite=0 padding_nonzero=0']
        stdout.append(f'{stage} upload_us=15.42 first_dispatch_us=5.7e+05 (may include JIT) warmups=10 samples=200 '
                      'dispatch_finish_us p50=302 p95=355 p99=433')
    # Do not impose an order between buffered stdout and independently logged UMD lines.
    return '\n'.join(envelope + stdout) + '\n'


class BenchmarkLog(unittest.TestCase):
    def test_valid_contract_all_rows(self):
        log = fake_benchmark_log()
        for rows in bench.ROWS:
            out = bench.check_log(log, '1', rows)
            self.assertEqual(out['rows'], rows)
            self.assertEqual(out['stages']['BFP2_B']['dispatch_finish_us']['p99'], 433)

    def test_log_fail_closed(self):
        original = fake_benchmark_log()
        rejects = [('[1] and remote', '[0] and remote'), ('Mount check passed:', 'Mount missing:'),
                   ('DRAM_PROGRAMMABLE_CORES=0', 'DRAM_PROGRAMMABLE_CORES=1'),
                   ('Closing devices in cluster completed.', 'Closing devices in cluster'),
                   ('Cluster destructor completed.', 'Cluster destructor started.'),
                   ('11x10 (cores=72', '10x10 (cores=72'), ('math_fidelity=HiFi4', 'math_fidelity=HiFi2'),
                   ('pre relative_l2=0.0016669', 'pre relative_l2=nan'), ('max_abs=0.0151', 'max_abs=0.751'),
                   ('nonfinite=0', 'nonfinite=1'), ('padding_nonzero=0', 'padding_nonzero=1'),
                   ('warmups=10', 'warmups=1'), ('samples=200', 'samples=199'), ('upload_us=15.42', 'upload_us=1e999'),
                   ('p95=355', 'p95=255'), ('p99=433', 'p99=10'), ('p50=302', 'p50=0'),
                   ('BF16 control pre readback_us=', 'BFP2_B pre readback_us='),
                   ('post relative_l2=', 'pre relative_l2='), ('using regular pages; pre-allocate hugepages', 'permission denied')]
        for a, b in rejects:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                self.assertIn(a, original)
                bench.check_log(original.replace(a, b, 1), '1', 1)
        for altered in (original + '| ERROR | UMD | test failure\n', original + original,
                        original.rsplit('BFP2_B', 1)[0], (old / 'device.log').read_text()):
            with self.assertRaises(ValueError):
                bench.check_log(altered, '1', 1)


class JournalReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        boot = case['boot_id']
        cls.pre = evidence.load(old / 'health-preflight/journal-index.jsonl', boot, False)
        cls.initial = evidence.load(old / 'health-postflight/journal-index.jsonl', boot, False)
        cls.full = evidence.load(audit / 'journal-index.jsonl', boot, False)
        cls.kernel = evidence.load(audit / 'kernel.jsonl', boot, True)
        cls.first = next(row for row in cls.full if row.mono >= marker)
        cls.first_suffix = cls.full[len(cls.pre)-1:cls.full.index(cls.first)+1]

    def test_historical_natural_coverage_and_health(self):
        self.assertEqual(self.initial, self.pre)
        self.assertEqual(marker - self.pre[-1].mono, 13736172)
        self.assertEqual(self.first.mono - marker, 16273901)
        times = iter([marker, marker, marker + 17_000_000, marker + 17_000_000])
        with patch.object(bench.subprocess, 'run', side_effect=AssertionError('must not use a live command')):
            waited = bench.wait_for_exit(self.pre, marker,
                lambda cursor, n, _remaining: self.first_suffix if n == 2 else [self.pre[-1]],
                lambda: next(times), lambda _: None)
        self.assertEqual(waited[-1], self.first)
        bench.check_final_wait(self.pre, waited, self.full)
        target, end = bench.health.recovery(case, self.kernel, self.full)
        history, blockers = bench.health.classify(self.kernel, target, end)
        self.assertEqual(len(history), 884)
        self.assertEqual(blockers, [])
        bench.health.check_coverage(self.kernel, self.full, end, 78948120223, marker)
        print(f'historical replay: immediate tail -13.736172s; first natural coverage +16.273901s; '
              f'{len(history)} historical diagnostics; {len(blockers)} blockers')

    def test_no_coverage_and_late_coverage(self):
        for suffix in ([self.pre[-1]], self.first_suffix):
            times = iter([marker, marker + bench.WAIT_US, marker + bench.WAIT_US])
            with self.assertRaisesRegex(ValueError, 'no natural journal coverage'):
                bench.wait_for_exit(self.pre, marker, lambda *_: suffix, lambda: next(times), lambda _: None)

    def test_lost_anchor_and_regressed_poll(self):
        with self.assertRaisesRegex(ValueError, 'cursor/continuity'):
            bench.wait_for_exit(self.pre, marker, lambda *_: self.first_suffix[1:], lambda: marker, lambda _: None)
        later_marker = self.first.mono + 1
        with self.assertRaisesRegex(ValueError, 'cursor/continuity'):
            bench.wait_for_exit(self.pre, later_marker,
                lambda _cursor, n, _t: self.first_suffix if n == 1 else [self.pre[-1]],
                lambda: later_marker, lambda _: None)

    def test_final_missing_wait_sample(self):
        with self.assertRaisesRegex(ValueError, 'preserve passive wait'):
            bench.check_final_wait(self.pre, self.first_suffix, self.initial)

    def test_poll_command_fields_anchor_errors_and_gap(self):
        raw = (audit / 'journal-index.jsonl').read_text().splitlines()
        capture = raw[len(self.pre)-1:len(self.pre)+3]
        self.assertGreater(len(capture), 3)
        for name, data, diag, error in [('ok', capture, '', ''), ('gap', capture[:1] + capture[2:], '', 'gap'),
                ('diag', capture, 'insufficient permissions', 'diagnostics'),
                ('wrongboot', [line.replace(case['boot_id'], 'f'*32) for line in capture], '', 'boot mismatch')]:
            with self.subTest(name=name), tempfile.TemporaryDirectory(dir=work) as tmp:
                def run(args, *, stdout, stderr, timeout, check):
                    self.assertIn('--cursor=' + self.pre[-1].cursor, args)
                    self.assertIn('--output-fields=_TRANSPORT,_BOOT_ID', args)
                    self.assertNotIn('--follow', args)
                    self.assertEqual(timeout, 2)
                    self.assertTrue(check)
                    stdout.write('\n'.join(data) + '\n')
                    stderr.write(diag)
                with patch.object(bench.subprocess, 'run', run):
                    call = lambda: bench.poll_index(self.pre[-1].cursor, Path(tmp) / 'poll.jsonl', case['boot_id'], 2)
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            call()
                    else:
                        self.assertEqual(call(), self.full[len(self.pre)-1:len(self.pre)+3])

    def test_expired_postflight_refuses_before_observation(self):
        with patch.object(bench.health, 'measure_clock', return_value=marker + bench.POST_US), \
             patch.object(bench.health, 'observe', side_effect=AssertionError('must remain offline')):
            with self.assertRaisesRegex(ValueError, 'outside exit deadline'):
                bench.journal_postflight(case, Path('/unused'), marker)

    def test_immediate_metadata_is_independent_and_preserved_on_change(self):
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            run = Path(tmp)
            pre = run / 'health-preflight'
            pre.symlink_to(old / 'health-preflight')
            changed = bench.health.read_json(pre / 'sysfs-after.json')
            changed['links']['0000:19:00.0']['aer']['aer_dev_nonfatal'] = 1
            with patch.object(bench.health, 'observe', return_value=changed):
                with self.assertRaisesRegex(ValueError, 'immediate postflight metadata changed'):
                    bench.immediate(case, run)
            self.assertEqual(json.loads((run / 'sysfs-immediate.json').read_text()), changed)

    def test_full_positive_postflight_with_offline_captures(self):
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            run = Path(tmp)
            pre = run / 'health-preflight'
            pre.symlink_to(old / 'health-preflight')
            observed = bench.health.read_json(pre / 'sysfs-after.json')
            raw_k = (audit / 'kernel.jsonl').read_text().splitlines(keepends=True)
            raw_i = (audit / 'journal-index.jsonl').read_text().splitlines(keepends=True)
            def capture(dest, is_kernel):
                src, rows = (raw_k, self.kernel) if is_kernel else (raw_i, self.full)
                dest.write_text(''.join(line for line, row in zip(src, rows) if row.mono <= self.first.mono))
            with patch.object(bench.health, 'observe', return_value=observed), \
                 patch.object(bench.health, 'measure_clock', return_value=marker + 17_000_000), \
                 patch.object(bench.health, 'capture_journal', capture), \
                 patch.object(bench, 'poll_index', return_value=self.first_suffix) as poll:
                bench.immediate(case, run)
                bench.journal_postflight(case, run, marker)
                self.assertEqual(poll.call_args.args[0], self.pre[-1].cursor)
            self.assertEqual(json.loads((run / 'health-postflight/summary.json').read_text())['journal_blockers'], 0)

    def test_late_fault_with_valid_continuity(self):
        # Alter only a newly covered kernel MESSAGE. Sequence, boot, anchors and independent stream match.
        k = next(n for n, r in enumerate(self.kernel) if r.cursor == self.first.cursor)
        original = (audit / 'kernel.jsonl').read_text().splitlines(keepends=True)
        needle = json.loads(original[k])
        self.assertIn('UFW BLOCK', needle['MESSAGE'])
        for message in ('pcieport 0000:18:00.0: AER: Uncorrected error', 'IOMMU event: IO_PAGE_FAULT',
                        'PM: suspend entry', 'kernel lost 99 messages'):
            needle['MESSAGE'] = message
            with self.subTest(message=message), tempfile.TemporaryDirectory(dir=work) as tmp:
                folder = Path(tmp)
                pre = folder / 'health-preflight'
                pre.symlink_to(old / 'health-preflight')
                final = folder / 'health-postflight'
                def capture_journal(dest, is_kernel):
                    if is_kernel:
                        dest.write_text(''.join(original[:k]) + json.dumps(needle) + '\n' + ''.join(original[k+1:]))
                    else:
                        dest.symlink_to(audit / 'journal-index.jsonl')
                observed = bench.health.read_json(pre / 'sysfs-after.json')
                with patch.object(bench.health, 'observe', return_value=observed), \
                     patch.object(bench.health, 'measure_clock', return_value=78948120223), \
                     patch.object(bench.health, 'capture_journal', capture_journal):
                    with self.assertRaisesRegex(ValueError, '1 unresolved historical or current journal blocker'):
                        bench.health.sample(case, final, pre, marker)
                self.assertIn(message, (final / 'blockers.jsonl').read_text())


class ShellOrder(unittest.TestCase):
    def test_actual_loop_with_offline_stubs(self):
        # Exercise the actual loop, not a reimplemented control-flow model. No launcher prefix is sourced.
        body = (lab / 'scripts/run_gate_bench.sh').read_text().split('for row in "${rows[@]}"; do', 1)[1]
        shell = r'''
set -Eeuo pipefail
cd "$1"
campaign=$1; fail=$2; rows=(1 2 4 8 32); lab=/fake; binary=/fake; previous=mount; grid=11x10
health=health; recovery=case; bench=bench; pci_id=1
new_run() { mkdir "$1"; }
prepare_mounts() { :; }; make_sandbox() { sandbox=(dummy "$@"); }; show_command() { :; }; check_target() { :; }
idle_checks() { printf 'preflight:%s\n' "$row"; }
timeout() {
    if [[ "$*" == *' health sample '* ]]; then printf 'health:%s:%s\n' "$row" "$previous"; return; fi
    [[ $1 == --verbose && $2 == --signal=TERM && $3 == --kill-after=5s && $4 == 115s &&
       "${*: -4}" == '11x10 10 200 --physical-authorized' ]] || return 99
    printf 'launch:%s\n' "$row" >&3
    [[ $row != 2 || $fail != device ]] || return 124
}
lock_and_holder_check() { printf 'holders:%s\n' "$row"; [[ $row != 2 || $fail != holder ]]; }
short() {
    case "$4" in
      clock) [[ $row != 2 || $fail != clock ]] || return 1; echo 12345 ;;
      immediate) printf 'metadata:%s\n' "$row"; [[ $row != 2 || $fail != metadata ]] ;;
      log) printf 'parser:%s\n' "$row" >&3; [[ $row != 2 || $fail != log ]] ;;
      *) return 99 ;;
    esac
}
python3() { [[ $3 == postflight ]] || return 99; printf 'journal:%s\n' "$row"; [[ $row != 2 || $fail != journal ]]; }
exec 3>&1
for row in "${rows[@]}"; do
'''
        for fault in ('none', 'device', 'clock', 'holder', 'metadata', 'journal', 'log'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory(dir=work) as tmp:
                result = subprocess.run(['bash', '-p', '-c', shell + body, 'offline', tmp, fault],
                                        capture_output=True, text=True, check=False, timeout=10)
                self.assertIn('launch:1\nholders:1\nmetadata:1\nparser:1\njournal:1',
                              re.sub(r'^rows=.*\n', '', result.stdout, flags=re.M))
                self.assertIn('launch:2\nholders:2\nmetadata:2\nparser:2',
                              re.sub(r'^rows=.*\n', '', result.stdout, flags=re.M))
                self.assertEqual('journal:2' in result.stdout, fault != 'clock')
                if fault == 'none':
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(re.findall(r'^launch:(\d+)$', result.stdout, re.M), ['1', '2', '4', '8', '32'])
                    self.assertIn('r8/health-postflight', result.stdout)
                    self.assertIn('ALL FIVE ROWS PASSED', result.stdout)
                else:
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertNotIn('launch:4', result.stdout)
                    self.assertNotIn('rows=2 PASS', result.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
