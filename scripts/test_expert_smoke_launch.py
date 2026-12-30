#!/usr/bin/env python3
"""Offline only: captured other-workload logs, synthetic T031 records and stubbed shell gates."""
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1]
WORK = LAB / '.scratch/expert-smoke'
SHELL = LAB / 'scripts/run_expert_smoke.sh'
CAPTURE = LAB / '.scratch/T028/authorized-smoke/r1'


def load(name):
    spec = importlib.util.spec_from_file_location(name, LAB / f'scripts/{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


smoke = load('expert_smoke_launch')
# Replay all inherited passive journal tests with temp writes redirected into this task's root.
replay = load('test_gate_bench_launch')
replay.work = WORK
JournalReplay = replay.JournalReplay


def fake_log(run):
    # Keep the observed namespace, UMD, Metal, JIT and shutdown envelope. Only the
    # T031 descriptor suffix and workload milestones/metrics are fabricated.
    capture = (CAPTURE / 'device.log').read_text().replace(str(CAPTURE), str(run))
    head, tail = capture.split('unit mesh open returned\n', 1)
    head = head.replace('logical=0 BDF=0000:19:00.0\n', 'logical=0 BDF=0000:19:00.0 physical=1\n')
    close = tail.split('mesh wrapper released; awaiting process exit\n', 1)[1]
    stages = [f'{stage} packed rows=1 relative_l2={rel} max_row_relative_l2={rel} min_row_cosine={cosine} '
              f'max_abs={err} nonfinite=0 nonzero_padding=0 pass=1'
              for stage, (rel, cosine, err) in zip(smoke.STAGES, [('1.01e-3', '.99999', '.015'), ('0.01', '.9999', '.125'),
                                                               ('.03', '.999', '.5'), ('0.040', '.9990', '.25')])]
    stages = [stage.replace('=.', '=0.') for stage in stages]
    return head + '\n'.join([smoke.GRID, smoke.BUILD, smoke.ENQUEUE, smoke.READBACK, smoke.DRAIN, smoke.CLOSE,
                             smoke.RELEASE, *stages, smoke.PASS, close])


class PhysicalLog(unittest.TestCase):
    def test_synthetic_from_observed_envelope_and_t031_marks(self):
        with tempfile.TemporaryDirectory(dir=WORK) as d:
            run = Path(d)
            log = run / 'device.log'
            text = fake_log(run)
            log.write_text(text)
            result = subprocess.run(['/usr/bin/python3', '-IBS', smoke.__file__, 'log', str(log)],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            out = json.loads(result.stdout)
            self.assertEqual(out['rows'], 1)
            self.assertEqual(out['bdf'], '0000:19:00.0')
            self.assertEqual(out['physical_index'], 1)
            self.assertEqual(list(out['stages']), list(smoke.STAGES))
            self.assertEqual(out['stages']['hidden'], dict(relative_l2=.03, max_row_relative_l2=.03,
                min_row_cosine=.999, max_abs=.5, nonfinite=0, nonzero_padding=0, passed=True))

    def test_refuses_target_or_order_or_content_drift(self):
        text = fake_log(WORK)
        replacements = [('[1] and remote', '[0] and remote'), ('and remote chip ids {}', 'and remote chip ids {2}'),
            ('Mount check passed:', 'Mount missing:'), ('lab-backed /tmp', 'host /tmp'), ('RLIMIT_CORE=0/0', 'RLIMIT_CORE=1/1'),
            ('DRAM_PROGRAMMABLE_CORES=0', 'DRAM_PROGRAMMABLE_CORES=1'), ('BDF=0000:19:00.0 physical=1', 'BDF=0000:49:00.0 physical=1'),
            ('physical=1', 'physical=0'), (' logical=0 BDF=', ' logical=1 BDF='), ('/tmp/umd_', '/elsewhere/umd_'),
            (smoke.GRID, smoke.GRID.replace('110+50', '109+51')), (smoke.BUILD, smoke.BUILD.replace('FP32', 'FP16')),
            (smoke.ENQUEUE, smoke.ENQUEUE+'\n'+smoke.ENQUEUE), (smoke.READBACK, ''), (smoke.DRAIN, 'expert queue drain failed'),
            (smoke.CLOSE, 'mesh close returned 0'), (smoke.RELEASE, ''), (smoke.PASS, 'expert: packed comparisons failed rows=1'),
            (smoke.ENQUEUE+'\n'+smoke.READBACK, smoke.READBACK+'\n'+smoke.ENQUEUE), ('gate packed rows=1', 'gate packed rows=2'),
            ('up packed rows=1', 'gate packed rows=1'), ('relative_l2=1.01e-3', 'relative_l2=nan'),
            ('max_row_relative_l2=1.01e-3', 'max_row_relative_l2=0.002'), ('min_row_cosine=0.99999', 'min_row_cosine=0.9998'),
            ('min_row_cosine=0.99999', 'min_row_cosine=1.001'), ('max_abs=0.015', 'max_abs=0.126'),
            ('max_abs=0.015', 'max_abs=1e999'), ('max_abs=0.015', 'max_abs=-1'),
            ('nonfinite=0', 'nonfinite=1'), ('nonzero_padding=0', 'nonzero_padding=1'), ('pass=1', 'pass=0'),
            ('Closing devices in cluster completed.', 'Closing devices in cluster'), ('Cluster destructor completed.', 'Epilogue.'),
            ('| warning  |', '| error    |'), ('using regular pages;', 'permission denied;'),
            ('warning: variable \'sync_count\'', 'error: variable \'sync_count\''),
            ('TT_CLUSTER_NAME not set', 'unrecognized PGD diagnostic')]
        for old, new in replacements:
            with self.subTest(old=old, new=new):
                self.assertIn(old, text)
                with self.assertRaises(ValueError):
                    smoke.check_log(text.replace(old, new, 1), WORK)
        for altered in (text.rstrip('\n'), text+text, text+'unknown expert host error\n',
                        (CAPTURE/'device.log').read_text(), text.replace('relative_l2=0.040', 'relative_l2=0.041')):
            with self.assertRaises(ValueError):
                smoke.check_log(altered, WORK)

    def test_close_and_stage_order_even_with_all_milestones_present(self):
        lines = fake_log(WORK).splitlines(keepends=True)
        for first, second in [('up packed', 'hidden packed'), ('up packed', 'output packed'),
                              (smoke.CLOSE, smoke.RELEASE), (smoke.PASS, 'Closing devices in cluster completed.')]:
            swapped = lines.copy()
            a = next(i for i, line in enumerate(lines) if first in line)
            b = next(i for i, line in enumerate(lines) if second in line)
            swapped[a], swapped[b] = swapped[b], swapped[a]
            with self.subTest(first=first, second=second), self.assertRaises(ValueError):
                smoke.check_log(''.join(swapped), WORK)


class PhysicalShell(unittest.TestCase):
    def test_actual_one_shot_tail_with_offline_stubs(self):
        # No live launcher prefix/functions are sourced. Stub every host/device operation.
        tail = SHELL.read_text().split('\n[[ -f "$mount_pass"', 1)[1]
        shell = r'''
set -Eeuo pipefail
cd "$1"
campaign="$PWD/one"; mount_run="$PWD/mount"; mount_pass="$mount_run/passed"
seal=offline; snapshot=fake; fail=$2; binary=/frozen/T031; fixture=/frozen/T030; kernels=/frozen/kernels
health=health; recovery=case; smoke=smoke; pci_id=1; grid=11x10
initialize_target() { :; }
new_run() { mkdir "$1"; }
prepare_mounts() { :; }
make_sandbox() { shift; sandbox=(dummy "$@"); }
show_command() { :; }
idle_checks() { echo preflight; [[ $fail != preflight ]]; }
overlap_check() { [[ $2 == prelaunch ]]; echo overlap; [[ $fail != overlap ]]; }
check_target() { echo target; [[ $fail != target ]]; }
timeout() {
    if [[ "$*" == *' health sample '* ]]; then
        [[ $* == *"$mount_run/health-preflight 0" ]]
        echo health; [[ $fail != health ]]; return
    fi
    [[ "$*" == '--verbose --signal=TERM --kill-after=5s 115s dummy /frozen/T031 1 /frozen/T030 /frozen/kernels 11x10 --physical-authorized' ]] || return 99
    echo launch >&3
    [[ $fail != device ]] || return 124
}
lock_and_holder_check() { [[ $2 == immediate ]]; echo holders; [[ $fail != holder ]]; }
short() {
    case "$4" in
      clock) echo marker >&3; [[ $fail != clock ]] || return 1; echo 12345 ;;
      immediate) echo metadata; [[ $fail != metadata ]] ;;
      log) echo parser >&3; [[ $fail != log ]] ;;
      *) return 99 ;;
    esac
}
python3() { [[ $3 == postflight && $6 == 12345 ]] || return 99; echo journal; [[ $fail != journal ]]; }
exec 3>&1
[[ -f "$mount_pass"'''
        for fault in ('none', 'mount', 'preflight', 'health', 'overlap', 'target', 'device', 'clock', 'holder', 'metadata', 'log', 'journal'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory(dir=WORK) as d:
                work = Path(d)
                mount = work / 'mount'
                mount.mkdir()
                if fault != 'mount':
                    (mount / 'passed').write_text('offline\nfake\n')
                def invoke():
                    return subprocess.run(['/usr/bin/bash', '-p', '-c', shell + tail, 'offline', d, fault],
                                          capture_output=True, text=True, timeout=10)
                result = invoke()
                self.assertEqual(result.returncode == 0, fault == 'none', result.stderr)
                if fault == 'mount':
                    self.assertFalse((work/'one').exists())
                    continue
                seq = (work/'one/sequence.log').read_text()
                if fault in ('preflight', 'health', 'overlap', 'target'):
                    self.assertNotIn('launch', result.stdout)
                else:
                    self.assertEqual(result.stdout.splitlines(), ['launch', 'marker', 'parser'])
                    self.assertIn('holders\nmetadata\n', seq)
                    self.assertEqual('\njournal\n' in seq, fault != 'clock')
                self.assertEqual('EXPERT SMOKE PASS' in seq, fault == 'none', seq)
                # No second attempt even when the first preflight, host process or postflight failed.
                second = invoke()
                self.assertNotEqual(second.returncode, 0)
                self.assertNotIn('launch', second.stdout)
                self.assertEqual((work/'one/sequence.log').read_text(), seq)

    def test_actual_command_builder_contains_only_r1_and_reserved_mounts(self):
        text = SHELL.read_text()
        def extract(name):
            return name + '() {' + text.split(f'\n{name}() {{', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        shell = extract('initialize_target') + extract('prepare_mounts') + extract('make_sandbox') + r'''
set -Eeuo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
out=$1; lab=/frozen/lab; tt=/frozen/sdk; bdf=0000:19:00.0
number=$2
snapshot_target() { echo "fakeboot $number 2:3:4:5 6:7 6:8 6:9 6:10"; }
check_target() { [[ $snapshot == "$(snapshot_target)" ]]; }
initialize_target >&2
mkdir "$placeholders" "$out/tmp"
for lock in "${locks[@]}"; do : > "$placeholders/${lock##*/}"; done
prepare_mounts
make_sandbox "$out" /frozen/lab/.scratch/expert-host/expert_host_physical 1 /frozen/lab/.scratch/full-expert \
    /frozen/lab/probes/expert_host/kernels 11x10 --physical-authorized
printf '%s\n' "${sandbox[@]}"
'''
        for index in ('1', '0', '2'):
            with self.subTest(index=index), tempfile.TemporaryDirectory(dir=WORK) as d:
                result = subprocess.run(['/usr/bin/bash', '-p', '-c', shell, 'offline', d, index],
                                        capture_output=True, text=True, timeout=10)
                if index != '1':
                    self.assertIn('Expected physical PCIe index 1', result.stderr)
                    self.assertEqual(result.stdout, '')
                    self.assertNotEqual(result.returncode, 0)
                    continue
                self.assertEqual(result.returncode, 0, result.stderr)
                ordered = result.stdout.splitlines()
                self.assertEqual(ordered[:8], ['bwrap', '--die-with-parent', '--unshare-net', '--ro-bind', '/', '/', '--dev', '/dev'])
                self.assertEqual(ordered.count('--dev-bind'), 1)
                self.assertEqual(ordered[8:14], ['--dev-bind', '/dev/tenstorrent/1', '/dev/tenstorrent/1',
                                               '--ro-bind', d+'/lock-mountpoints-1', '/dev/shm'])
                for i, kind in enumerate(smoke.post.evidence.base.KINDS):
                    path = f'/dev/shm/TT_UMD_LOCK.{kind}_1_PCIe'
                    self.assertEqual(ordered[14+3*i:17+3*i], ['--bind', path, path])
                self.assertIn('--clearenv', ordered)
                self.assertIn('/frozen/lab/scripts/check_expert_smoke_mount.sh', ordered)
                self.assertEqual(ordered[-6:], ['/frozen/lab/.scratch/expert-host/expert_host_physical', '1',
                    '/frozen/lab/.scratch/full-expert', '/frozen/lab/probes/expert_host/kernels', '11x10', '--physical-authorized'])

    def test_cli_needs_clean_entry_attestation(self):
        # Missing attestation is refused before reading a seal or making a state directory.
        result = subprocess.run(['/usr/bin/bash', '-p', SHELL, '--authorized-once', 'a' * 64],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertIn('--attest-clean-entry', result.stderr)

    def test_actual_overlap_guard_direct_exec_wrapper_and_missing_ps(self):
        text = SHELL.read_text()
        func = 'overlap_check() {' + text.split('\noverlap_check() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        for mode in ('direct', 'pipeline', 'other', 'missing'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(dir=WORK) as d:
                dummy = Path(d) / SHELL.name
                dummy.write_text(r'''set -Eeuo pipefail
work=${BASH_SOURCE[0]%/*}
ps() {
    [[ $DUMMY != missing ]] || return 127
    # Never sample the host roster, only these two test processes.
    /usr/bin/ps -p "$$,$PPID" -o pid=,comm=,args=
    if [[ $DUMMY == other ]]; then
        printf '%s\n' '999991 bash bash -p scripts/run_expert_smoke.sh --authorized-once dummy' \
          '999992 expert_host_phy /offline/dummy' '999993 gate_bench_phys /offline/dummy' \
          '999994 bash bash -p .scratch/gate-launch/rev2/run_gate_bench.sh --mount-check dummy' \
          '999995 python3 python3 -IBS scripts/run_host_echo_t029.py authorized-once --confirmed-idle'
    fi
}
''' + func + 'overlap_check "$work"\necho no-overlap\n')
                call = f'/usr/bin/bash -p {shlex.quote(str(dummy))} --mount-check dummy'
                wrapper = f'set -o pipefail; {call} | /usr/bin/awk 1' if mode == 'pipeline' else 'exec ' + call
                result = subprocess.run(['/usr/bin/bash', '-p', '-c', f'export DUMMY={mode}; {wrapper}'],
                                        capture_output=True, text=True, timeout=10)
                found = (Path(d) / 'overlap-preflight.log').read_text()
                self.assertEqual(result.returncode == 0, mode == 'direct', result.stderr)
                self.assertEqual('no-overlap' in result.stdout, mode == 'direct')
                if mode == 'pipeline':
                    self.assertIn('set -o pipefail;', found)
                if mode == 'other':
                    self.assertEqual(len(found.splitlines()), 5, found)
                if mode == 'missing':
                    self.assertEqual(result.returncode, 127)


if __name__ == '__main__':
    if sys_args := sys.argv[1:]:
        if len(sys_args) == 2 and sys_args[0] == '--write-synthetic-log':
            path = Path(sys_args[1]).absolute()
            if path.parent != WORK:
                raise SystemExit('synthetic output must be directly in .scratch/expert-smoke')
            with path.open('x') as f:
                f.write(fake_log(WORK))
            raise SystemExit(0)
    unittest.main(verbosity=2)
