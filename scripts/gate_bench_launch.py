#!/usr/bin/env python3
"""Benchmark log validator and passive postflight, using the sealed T028 health policy."""
import importlib.util
import json
import math
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

spec = importlib.util.spec_from_file_location('gate_health_t028', Path(__file__).with_name('gate_health_t028.py'))
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)
evidence = health.evidence
need = health.need
WAIT_US = 30 * health.US
POST_US = 45 * health.US
ROWS = (1, 2, 4, 8, 32)

# std::ostream defaultfloat; decimal point fixed by the sandbox locale.
NUM = r'[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?'
METRIC = re.compile(rf'relative_l2=({NUM}) max_abs=({NUM}) nonfinite=0 padding_nonzero=0')
TIMINGS = re.compile(rf'upload_us=({NUM}) first_dispatch_us=({NUM}) \(may include JIT\) warmups=10 samples=200 '
                     rf'dispatch_finish_us p50=({NUM}) p95=({NUM}) p99=({NUM})')
ALLOWED = ('using regular pages; pre-allocate hugepages', 'Unknown motherboard',
           'No Physical Grouping Descriptor file found')


def numbers(match):
    vals = tuple(map(float, match.groups()))
    need(all(math.isfinite(v) and v >= 0 for v in vals), 'non-finite or negative benchmark metric')
    return vals


def check_log(text, index, rows):
    need(rows in ROWS, 'unsupported active row count')
    lines = text.splitlines()
    evidence.base.check_opening(lines, index)
    need(sum(line == f'Mount check passed: read-only root, sole P150a node (PCIe index {index}), '
                    'shared locks, lab-backed /tmp, core limit zero' for line in lines) == 1,
         'missing or duplicate in-namespace mount proof')
    for line in lines:
        level = re.search(r'\|\s*(warning|error|critical|fatal)\s*\|', line, re.I)
        if level:
            need(level[1].lower() == 'warning' and any(allowed in line for allowed in ALLOWED),
                 f'unexpected runtime warning/error: {line}')
    # The benchmark does not print the smoke program's descriptor/explicit-close milestones.
    # Check the actual UMD open/teardown logs, independently from buffered std::cout lines.
    need(any('TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0' in line for line in lines),
         'missing DRAM programmable-core-disable evidence')
    def runtime_line(message):
        return [i for i, line in enumerate(lines) if re.search(
            rf'\|\s*info\s*\|\s*UMD\s*\|\s*{re.escape(message)} \(cluster\.cpp:[0-9]+\)$', line)]
    close = runtime_line('Closing devices in cluster completed.')
    destroy = runtime_line('Cluster destructor completed.')
    opens = [i for i, line in enumerate(lines) if 'Opening local chip ids/' in line]
    need(len(close) == len(destroy) == 1 and max(opens) < close[0] < destroy[0], 'missing or misordered UMD close')

    core = 'RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0'
    grid = 'live grid verified: 11x10 (cores=72, ranges=2)'
    stages = ('BF16 control', 'BFP2_B')
    labels = tuple(stage + suffix for stage in stages for suffix in (':', ' '))
    milestones = [line for line in lines if line.startswith(('RLIMIT_CORE=', 'live grid verified:', *labels,
                                                             'pre relative_l2=', 'post relative_l2=',
                                                             'begin BF16', 'begin BFP2_B', 'exception '))]
    need(len(milestones) == 14 and milestones[:2] == [core, grid],
         'wrong count/order of benchmark milestones (or unexpected failure marker)')
    result = {'rows': rows, 'warmups': 10, 'samples': 200, 'stages': {}}
    for n, stage in enumerate(stages):
        program, pre_read, pre_metric, post_read, post_metric, timings = milestones[2 + 6*n:8 + 6*n]
        need(program == stage + ': program constructed (cores=72, ranges=2, fp32_dest_acc_en=1, math_fidelity=HiFi4)',
             f'{stage}: missing or different program configuration')
        summary = {}
        for phase, read, met in [('pre', pre_read, pre_metric), ('post', post_read, post_metric)]:
            latency = re.fullmatch(rf'{re.escape(stage)} {phase} readback_us=({NUM})', read)
            metric = re.fullmatch(phase + ' ' + METRIC.pattern, met)
            need(latency is not None and metric is not None, f'{stage}: malformed or misordered {phase} readback/oracle')
            rel, abs_error = numbers(metric)
            need(rel <= .10 and abs_error <= .75, f'{stage}: {phase} oracle threshold exceeded')
            summary[phase] = dict(readback_us=numbers(latency)[0], relative_l2=rel, max_abs=abs_error,
                                  nonfinite=0, padding_nonzero=0)
        match = re.fullmatch(re.escape(stage) + ' ' + TIMINGS.pattern, timings)
        need(match is not None, f'{stage}: wrong benchmark timing fields or counts')
        upload, first, p50, p95, p99 = numbers(match)
        need(0 < p50 <= p95 <= p99 and upload > 0 and first > 0, f'{stage}: invalid latency or percentile order')
        result['stages'][stage] = dict(summary, upload_us=upload, first_dispatch_us=first,
                                       dispatch_finish_us=dict(p50=p50, p95=p95, p99=p99))
    return result


def poll_index(cursor, out, boot, remaining):
    # Include the anchor. journalctl may otherwise seek to a nearby surviving cursor.
    with out.open('x', encoding='utf-8') as output, out.with_suffix('.stderr').open('x') as stderr:
        subprocess.run(['journalctl', '-b', '--all', '--no-pager', '-o', 'json',
                        '--output-fields=_TRANSPORT,_BOOT_ID', f'--cursor={cursor}'],
                       stdout=output, stderr=stderr, timeout=min(3, remaining), check=True)
    need(out.with_suffix('.stderr').stat().st_size == 0, 'journal wait diagnostics on stderr')
    return evidence.load(out, boot, False)


def wait_for_exit(pre_index, marker, poll, clock=health.measure_clock, sleep=time.sleep):
    anchor = pre_index[-1]
    need(anchor.mono <= marker, 'preflight journal tail is after process exit')
    previous = [anchor]
    deadline = marker + WAIT_US
    attempt = 0
    while (now := clock()) < deadline:
        attempt += 1
        rows = poll(anchor.cursor, attempt, (deadline - now) / health.US)
        need(rows[:len(previous)] == previous, 'passive journal cursor/continuity changed')
        # poll_index validates every row's boot, sequence, and monotonic order, including the anchor.
        now = clock()
        need(rows[-1].mono <= now, 'future monotonic time in passive wait')
        if now < deadline and rows[-1].mono >= marker:
            return rows
        previous = rows
        sleep(min(1, max(0, (deadline - now) / health.US)))
    raise ValueError('no natural journal coverage within 30s of process exit')


def check_final_wait(pre_index, waited, final_index):
    expected = pre_index[:-1] + waited
    need(final_index[:len(expected)] == expected, 'final journal does not preserve passive wait records')


def immediate(case, run):
    after = health.observe(case)
    with (run / 'sysfs-immediate.json').open('x') as out:
        out.write(health.json_text(after))
    need(after == health.read_json(run / 'health-preflight/sysfs-after.json'), 'immediate postflight metadata changed')
    need(not health.metadata_blockers(after['links']), 'immediate postflight nonzero AER')


def journal_postflight(case, run, marker):
    def expired(_sig, _frame):
        raise TimeoutError('45s postflight deadline reached')

    need(0 <= health.measure_clock() - marker < POST_US, 'postflight started outside exit deadline')
    prior_handler = signal.signal(signal.SIGALRM, expired)
    try:
        remaining = marker + POST_US - health.measure_clock()
        need(remaining > 0, 'postflight deadline reached before journal check')
        signal.setitimer(signal.ITIMER_REAL, remaining / health.US)
        pre = run / 'health-preflight'
        final = run / 'health-postflight'
        boot = case['boot_id']
        pre_index = evidence.load(pre / 'journal-index.jsonl', boot, False)
        wait = run / 'journal-wait'
        wait.mkdir(mode=0o700)
        waited = wait_for_exit(pre_index, marker, lambda cursor, n, remaining: poll_index(
            cursor, wait / f'{n:02d}.jsonl', boot, remaining), clock=health.measure_clock)
        print(f'Passive journal coverage through {waited[-1].mono}us; exit marker {marker}us', flush=True)
        health.sample(case, final, pre, marker)
        check_final_wait(pre_index, waited, evidence.load(final / 'journal-index.jsonl', boot, False))
        need(health.measure_clock() < marker + POST_US, 'journal postflight missed deadline')
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, prior_handler)


def main(args):
    if len(args) == 4 and args[0] == 'log':
        print(json.dumps(check_log(Path(args[1]).read_text(encoding='utf-8'), args[2], int(args[3])), indent=2))
    elif len(args) == 3 and args[0] == 'immediate':
        immediate(health.read_json(Path(args[1])), Path(args[2]))
    elif len(args) == 4 and args[0] == 'postflight':
        journal_postflight(health.read_json(Path(args[1])), Path(args[2]), evidence.decimal(args[3]))
    else:
        raise ValueError('usage: gate_bench_launch.py {log FILE INDEX ROWS | immediate CASE RUN | postflight CASE RUN EXIT_US}')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as err:
        sys.exit(f'gate benchmark refused: {err}')
