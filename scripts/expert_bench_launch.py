#!/usr/bin/env python3
"""Validate the T037 benchmark log; reuse the sealed T028 passive health gates."""
import importlib.util
import json
import math
from pathlib import Path
import re
import subprocess
import sys

_spec = importlib.util.spec_from_file_location('gate_bench_launch', Path(__file__).with_name('gate_bench_launch.py'))
post = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(post)
need = post.need

BDF = '0000:19:00.0'
MOUNT = 'Mount check passed: read-only root, sole P150a node (PCIe index 1), shared locks, lab-backed /tmp, core limit zero'
CORE = 'RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0'
DISCOVERY = f'begin physical discovery (TT_VISIBLE_DEVICES={BDF})'
GRID = 'live grid verified: 11x10 (110 distinct TENSIX workers; 110+50 down waves)'
BUILD = 'expert: five workloads constructed (HiFi4, FP32 destination, BF16 stage boundaries)'
TIMING = re.compile(r'rows=(1|2|4|8|32) first_ns=([1-9]\d*) warmups=10 samples=200 p50_ns=([1-9]\d*) p95_ns=([1-9]\d*) p99_ns=([1-9]\d*) \(host wall time, nearest rank\)')
DRAIN = 'expert: queue drained'
CLOSE = 'mesh close returned 1'
RELEASE = 'expert: mesh wrapper released'
# Exact global and worst-row L2 max, per-row cosine min, and active max-abs from fixture.hpp.
STAGES = {'gate': (.010, .9999, .125), 'up': (.010, .9999, .125),
          'hidden': (.030, .9990, .50), 'output': (.040, .9990, .25)}
NUM = r'[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?'
FIELDS = ('relative_l2', 'max_row_relative_l2', 'min_row_cosine', 'max_abs')
METRIC = re.compile(r'(gate|up|hidden|output) packed rows=(?:1|2|4|8|32) ' +
                    ' '.join(rf'{field}=({NUM})' for field in FIELDS) +
                    r' nonfinite=(0) nonzero_padding=(0) pass=(1)')
RUNTIME = re.compile(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+ \|\s*([a-z]+)\s*\|\s*([A-Za-z0-9_]+)\s*\| (.*)')
UMD = {'Opening local chip ids/PCIe ids: {0}/[1] and remote chip ids {}': 'open',
       'Closing devices in cluster': 'umd-closing', 'Closing devices in cluster completed.': 'umd-closed',
       'Cluster destructor started.': 'umd-destroying', 'Cluster destructor completed.': 'umd-destroyed'}
DRAM = 'TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0 — force disabling DRAM programmable cores'
TT = '/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal'
PROF = re.escape(TT + '/tt_metal/impl/dispatch/kernels/cq_realtime_profiler') + r'(?:_push)?\.cpp'
JIT = tuple(map(re.compile, (
    r'Building (?:brisc|ncrisc), compile step:',
    re.escape(TT + '/runtime/sfpi/compiler/bin/riscv-tt-elf-g++') + r' -[^\n]+',
    r'In file included from \.\./kernel_includes\.hpp:[0-9]+,',
    r' +from ' + re.escape(TT + '/tt_metal/hw/firmware/src/tt-1xx/') + r'(?:b|nc)risck\.cc:[0-9]+:',
    PROF + r": In function 'void (?:realtime_profiler_sync|kernel_main)\(\)':",
    PROF + r":[0-9]+:[0-9]+: warning: variable '(?:sync_count|wait_iters|loop_count|push_count)' set but not used \[-Wunused-but-set-variable=\]",
    r' *[0-9]+ \| +uint32_t (?:sync_count|wait_iters|loop_count|push_count) = 0;',
    r' +\| +\^~+',
)))


def check_log(text, run):
    need(text.endswith('\n'), 'truncated device log')
    lines = text.split('\n')[:-1]
    kinds = post.evidence.base.KINDS
    for i, kind in enumerate(kinds):
        need(len(lines) > i and re.fullmatch(rf'/dev/shm/TT_UMD_LOCK\.{kind}_1_PCIe same writable host device:inode=[0-9]+:[0-9]+', lines[i]),
             f'missing or misordered {kind} shared-lock proof')
    need(len(lines) >= 8 and re.fullmatch(r'tmpfile succeeded: /tmp/#[0-9]+ \(deleted\)', lines[4]) and
         lines[5:8] == [MOUNT, CORE, DISCOVERY], 'missing or misordered namespace, core or discovery proof')
    descriptor = re.compile(rf'descriptor={re.escape(str(run / "tmp"))}/umd_[A-Za-z0-9]+/cluster_descriptor\.yaml logical=0 BDF={re.escape(BDF)} physical=1')
    need(re.fullmatch(r'r(1|2|4|8|32)', run.name), 'invalid case directory')
    rows = int(run.name[1:])
    expected = ['open', 'dram-off', 'descriptor', GRID, BUILD, *STAGES, *STAGES, 'timing',
                DRAIN, CLOSE, RELEASE, 'umd-closing', 'umd-closed', 'umd-destroying', 'umd-destroyed']
    stages = {s: [] for s in STAGES}
    cursor = 0
    pgd = []
    for line in lines[8:]:
        event = None
        if pgd:
            need(re.fullmatch(pgd.pop(0), line), f'unexpected PGD diagnostic: {line}')
            continue
        if descriptor.fullmatch(line):
            event = 'descriptor'
        elif line in (GRID, BUILD, DRAIN, CLOSE, RELEASE):
            event = line
        elif match := TIMING.fullmatch(line):
            event = 'timing'
            count, first, median, p95, p99 = map(int, match.groups())
            need(count == rows and median <= p95 <= p99, 'wrong row or percentile order')
        elif match := METRIC.fullmatch(line):
            event = match[1]
            need(f' packed rows={rows} ' in line, 'wrong comparison row')
            rel, row_rel, cosine, max_abs = map(float, match.group(2, 3, 4, 5))
            need(all(math.isfinite(v) for v in (rel, row_rel, cosine, max_abs)), f'{event}: nonfinite metric')
            l2_limit, cosine_min, abs_limit = STAGES[event]
            need((rows != 1 or rel == row_rel) and 0 <= rel <= row_rel <= l2_limit and cosine_min <= cosine <= 1 and 0 <= max_abs <= abs_limit,
                 f'{event}: failed packed-reference bounds or inconsistent relative L2')
            stages[event].append(dict(zip(FIELDS, (rel, row_rel, cosine, max_abs))))
        elif match := RUNTIME.fullmatch(line):
            level, category, message = match.groups()
            src = re.fullmatch(r'(.*) \(([\w.-]+):[0-9]+\)', message)
            msg, file = src.groups() if src else (message, None)
            if 'Opening local chip ids/' in msg or msg in UMD or any(msg.startswith(s) for s in ('Closing devices in cluster', 'Cluster destructor')):
                need(level == 'info' and category == 'UMD' and file == 'cluster.cpp' and msg in UMD,
                     f'unexpected UMD mapping or teardown: {line}')
                event = UMD[msg]
            elif 'TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES' in message:
                need((level, category, file, msg) == ('info', 'Metal', 'metal_env.cpp', DRAM), f'unexpected DRAM-core evidence: {line}')
                event = 'dram-off'
            elif level == 'warning':
                if category == 'Fabric' and message == 'No Physical Grouping Descriptor file found; mapping without a PGD. Searched:':
                    path = run / 'tests/tt_metal/tt_fabric/physical_groupings/default_physical_grouping_descriptor.textproto'
                    pgd = [re.escape(f'  - {path}'), 'TT_CLUSTER_NAME not set', r' \(physical_grouping_descriptor_core\.cpp:[0-9]+\)']
                else:
                    need((category == 'UMD' and file == 'silicon_sysmem_manager.cpp' and re.fullmatch(
                          r'Sysmem \(0x[0-9a-f]+ bytes\) using regular pages; pre-allocate hugepages for better DMA performance \(e\.g\. 1 × 1GB or 512 × 2MB; on AArch64 also 2 × 512MB\)\.', msg)) or
                         (category == 'Always' and file == 'physical_system_discovery.cpp' and re.fullmatch(
                          r"Unknown motherboard '[^']+' for chip_id=0 \(bus_id=0x19\) — falling back to bus_id as tray_id\. Add this motherboard and its bus IDs to mobo_to_bus_ids in physical_system_discovery\.cpp\.", msg)),
                         f'unexpected runtime warning: {line}')
            else:
                need(level in ('info', 'debug', 'trace') and file is not None, f'unexpected runtime diagnostic: {line}')
        else:
            need('descriptor' in expected[:cursor] and 'gate' not in expected[:cursor] and
                 any(p.fullmatch(line) for p in JIT), f'unexpected device line: {line}')
        if event is not None:
            need(cursor < len(expected) and event == expected[cursor], f'missing, duplicated or misordered milestone: {line}')
            cursor += 1
    need(cursor == len(expected) and not pgd, f'incomplete device log; next milestone: {expected[cursor:cursor+1]}')
    return dict(rows=rows, grid='11x10', physical_index=1, bdf=BDF, stages=stages,
                first_ns=first, p50_ns=median, p95_ns=p95, p99_ns=p99, warmups=10, samples=200)


def main(args):
    if len(args) == 2 and args[0] == 'log':
        log = Path(args[1]).absolute()
        print(json.dumps(check_log(log.read_bytes().decode('utf-8'), log.parent), indent=2))
    elif len(args) == 3 and args[0] == 'immediate':
        post.immediate(post.health.read_json(Path(args[1])), Path(args[2]))
    elif len(args) == 4 and args[0] == 'postflight':
        post.journal_postflight(post.health.read_json(Path(args[1])), Path(args[2]), post.evidence.decimal(args[3]))
    else:
        raise ValueError('usage: expert_bench_launch.py {log FILE | immediate CASE RUN | postflight CASE RUN EXIT_US}')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as err:
        sys.exit(f'expert benchmark refused: {err}')
