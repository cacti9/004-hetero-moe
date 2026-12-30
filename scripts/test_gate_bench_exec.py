#!/usr/bin/env python3
"""Exercise only the frozen overlap guard against controlled dummy processes; no live gate checks."""
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1]
WORK = LAB / '.scratch/gate-launch/rev2'
OLD = LAB / 'scripts/run_gate_bench.sh'
NEW = WORK / 'run_gate_bench.sh'


def guard(script):
    return script.split('\nidle_checks() {\n', 1)[1].split('\n}\n', 1)[0]


class Invocation(unittest.TestCase):
    def test_only_expected_launcher_changes(self):
        old = OLD.read_text()
        new = NEW.read_text()
        expected = old.replace('usage: bash -p scripts/run_gate_bench.sh ',
                               'usage: exec bash -p .scratch/gate-launch/rev2/run_gate_bench.sh ')
        expected = expected.replace('$(dirname "${BASH_SOURCE[0]}")/..', '$(dirname "${BASH_SOURCE[0]}")/../../..')
        expected = expected.replace('out="$lab/.scratch/gate-launch"', 'out="$lab/.scratch/gate-launch/rev2"')
        self.assertEqual(new, expected)
        self.assertEqual(guard(new), guard(old))

    def run_dummy(self, wrapper='direct', simulated='normal'):
        with tempfile.TemporaryDirectory(dir=WORK) as d:
            path = Path(d)
            dummy = path / 'run_gate_bench.sh'
            dummy.write_text(r'''set -Eeuo pipefail
[[ $- == *p* && $1 == --mount-check && $2 == dummy-seal ]]
work=${BASH_SOURCE[0]%/*}
lock_and_holder_check() { :; }
loginctl() { printf 'dummy got past overlap guard\n'; }
ps() {
    [[ "$*" == '-eo pid=,comm=,args=' ]] || return 98
    if [[ $DUMMY_PS == missing ]]; then
        printf 'dummy process listing unavailable\n' >&2
        return 127
    fi
    # Sample only the dummy and its parent to demonstrate real exec/argv behavior,
    # not the system-wide process roster or any accelerator/holder/login state.
    /usr/bin/ps -p "$$,$PPID" -o pid=,comm=,args= | tee "$work/test-processes.log"
    if [[ $DUMMY_PS == other ]]; then
        printf '%s\n' '99999991 bash bash -p .scratch/gate-launch/rev2/run_gate_bench.sh --authorized-once dummy-seal'
        printf '%s\n' '99999992 bash bash scripts/run_gate_t028.sh --authorized-once'
        printf '%s\n' '99999993 bash bash scripts/run_gate_bench.sh --mount-check dummy-seal'
        printf '%s\n' '99999994 run_gate_t027.s /usr/bin/bash scripts/run_gate_t027.sh --mount-check'
        printf '%s\n' '99999995 gate_bench_phys /offline/dummy-benchmark'
        printf '%s\n' '99999996 gate_multicore_ /offline/dummy-smoke'
        printf '%s\n' '99999997 bfp2_dummy /offline/dummy-bfp2'
    fi
}
idle_checks() {
''' + guard(NEW.read_text()) + '\n}\nidle_checks "$work"\n')
            launch = 'bash -p ' + shlex.quote(str(dummy)) + ' --mount-check dummy-seal'
            command = ('exec ' + launch if wrapper == 'direct' else 'set -o pipefail; ' + launch + ' | /usr/bin/awk 1')
            result = subprocess.run(['/usr/bin/bash', '-p', '-c', 'DUMMY_PS=' + simulated + '; export DUMMY_PS; ' + command],
                                    cwd=LAB, capture_output=True, text=True, timeout=10)
            overlap = (path / 'overlap-preflight.log').read_text()
            roster_file = path / 'test-processes.log'
            roster = roster_file.read_text() if roster_file.exists() else ''
            return result, overlap, roster

    def test_direct_exec_passes_with_no_other_launch(self):
        result, overlap, roster = self.run_dummy()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(overlap, '')
        self.assertIn('dummy got past overlap guard', result.stdout)
        self.assertEqual(roster.count(' --mount-check dummy-seal'), 1)
        self.assertNotIn('set -o pipefail;', roster)
        print('direct exec: sole matching dummy PID excluded as self; no overlap', flush=True)

    def test_parent_pipeline_is_still_detected(self):
        result, overlap, _ = self.run_dummy(wrapper='pipeline')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('set -o pipefail;', overlap)
        self.assertIn(' --mount-check dummy-seal | /usr/bin/awk 1', overlap)
        self.assertNotIn('dummy got past overlap guard', result.stdout)
        print('pipeline: parent wrapper still rejected by unchanged guard', flush=True)

    def test_other_launch_and_workload_markers_still_detected(self):
        result, overlap, _ = self.run_dummy(simulated='other')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual([int(line.split()[0]) for line in overlap.splitlines()], list(range(99999991, 99999998)))
        self.assertNotIn('dummy got past overlap guard', result.stdout)
        print('overlap: seven injected launcher/workload matches rejected', flush=True)

    def test_missing_process_listing_fails_closed(self):
        result, overlap, _ = self.run_dummy(simulated='missing')
        self.assertEqual(result.returncode, 127)
        self.assertEqual(overlap, '')
        self.assertIn('dummy process listing unavailable', result.stderr)
        self.assertNotIn('dummy got past overlap guard', result.stdout)
        print('missing process listing: pipeline status 127 propagated', flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
