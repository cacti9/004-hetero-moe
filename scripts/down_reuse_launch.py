#!/usr/bin/env python3
"""T140 down-only evidence and inherited T069 reviewed postflight."""
import hashlib
import json
import statistics
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from gate_overlap_launch import reviewed, trusted, post, need, BDF, digest, postflight

LAB=Path(__file__).resolve().parents[1]
ARMS=('waves','reuse')
KERNELS=LAB/'probes/down_handoff/kernels'
from expert_bfp8_launch import layout
TIMING=re.compile(r'(waves|reuse) first_ns=([1-9][0-9]*) warmups=10 samples=200 p50_ns=([1-9][0-9]*) p95_ns=([1-9][0-9]*) p99_ns=([1-9][0-9]*)')
GRID = 'live grid verified: 11x10 (110 distinct TENSIX workers; 110+50 down waves)'
BUILD = 'down T136 waves=2 reuse=1 BFP8_B 1088 M8 K2304 group8 depth8 HiFi4 FP32 SyncHalf tail=2'
DRAIN = 'expert: queue drained'
CLOSE = 'mesh close returned 1'
RELEASE = 'expert: mesh wrapper released'
PHASES={'pre':ARMS,'reverse':ARMS[::-1],'post':ARMS[::-1]}
CHECKS='poison+oracle checks=424 pre=AB,BA warmups=10 pairs=200'


def labels():
    return [f'{phase}-{arm}-{suffix}' for phase,order in PHASES.items() for arm in order for suffix in ('poison','output')]


def check_log(text, run):
    need(run.name=='r1','wrong case directory')
    need(text.endswith('\n') and '\x00' not in text and '\r' not in text, 'truncated or corrupt device log')
    lines = text.split('\n')[:-1]
    for i, kind in enumerate(post.evidence.base.KINDS):
        need(len(lines) > i and re.fullmatch(rf'/dev/shm/TT_UMD_LOCK\.{kind}_1_PCIe same writable host device:inode=[0-9]+:[0-9]+', lines[i]),
             f'missing or misordered shared-lock proof: {kind}')
    need(len(lines) >= 8 and re.fullmatch(r'tmpfile succeeded: /tmp/#[0-9]+ \(deleted\)', lines[4]) and
         lines[5:7] == [trusted.MOUNT, trusted.CORE], 'missing or misordered mount/core proof')
    start=7
    need(len(lines) > start and lines[start] == trusted.DISCOVERY, 'missing reserved discovery marker')
    descriptor = re.compile(rf'descriptor={re.escape(str(run / "tmp"))}/umd_[A-Za-z0-9]+/cluster_descriptor\.yaml logical=0 BDF={re.escape(BDF)} physical=1')
    plain=[GRID,BUILD,*[x+' words=40960 exact PASS' for x in labels()],CHECKS]
    expected=['open','dram-off','descriptor',*plain,*ARMS,DRAIN,CLOSE,RELEASE,'umd-closing','umd-closed','umd-destroying','umd-destroyed']
    plain.extend([DRAIN,CLOSE,RELEASE])
    result=dict(rows=1,grid='11x10',physical_index=1,bdf=BDF,timing={})
    cursor,pgd=0,[]
    for line in lines[start + 1:]:
        if pgd:
            need(re.fullmatch(pgd.pop(0), line) is not None, f'bad PGD diagnostic: {line}')
            continue
        event = None
        if descriptor.fullmatch(line):
            event = 'descriptor'
        elif line in plain:
            event = line
        elif m := TIMING.fullmatch(line):
            arm = m[1]
            first, p50, p95, p99 = map(int, m.groups()[1:])
            need(p50 <= p95 <= p99, 'timing percentiles out of order')
            event = arm
            result['timing'][arm] = dict(first_ns=first, p50_ns=p50, p95_ns=p95, p99_ns=p99, warmups=10, samples=200)
        elif m := trusted.RUNTIME.fullmatch(line):
            level, category, message = m.groups()
            part = re.fullmatch(r'(.*) \(([\w.-]+):[0-9]+\)', message)
            msg, src = part.groups() if part else (message, None)
            if 'Opening local chip ids/' in msg or any(msg.startswith(x) for x in ('Closing devices in cluster', 'Cluster destructor')):
                need((level, category, src) == ('info', 'UMD', 'cluster.cpp') and msg in trusted.UMD,
                     f'unexpected UMD identity or teardown: {line}')
                event = trusted.UMD[msg]
            elif 'TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES' in message:
                need((level, category, src, msg) == ('info', 'Metal', 'metal_env.cpp', trusted.DRAM), 'wrong DRAM mode')
                event = 'dram-off'
            elif level == 'warning':
                if category == 'Fabric' and message == 'No Physical Grouping Descriptor file found; mapping without a PGD. Searched:':
                    path = run / 'tests/tt_metal/tt_fabric/physical_groupings/default_physical_grouping_descriptor.textproto'
                    pgd = [re.escape(f'  - {path}'), 'TT_CLUSTER_NAME not set', r' \(physical_grouping_descriptor_core\.cpp:[0-9]+\)']
                else:
                    need((category == 'UMD' and src == 'silicon_sysmem_manager.cpp' and re.fullmatch(
                         r'Sysmem \(0x[0-9a-f]+ bytes\) using regular pages; pre-allocate hugepages for better DMA performance \(e\.g\. 1 × 1GB or 512 × 2MB; on AArch64 also 2 × 512MB\)\.', msg)) or
                         (category == 'Always' and src == 'physical_system_discovery.cpp' and re.fullmatch(
                         r"Unknown motherboard '[^']+' for chip_id=0 \(bus_id=0x19\) — falling back to bus_id as tray_id\. Add this motherboard and its bus IDs to mobo_to_bus_ids in physical_system_discovery\.cpp\.", msg)),
                         f'unexpected runtime warning: {line}')
            else:
                need(level in ('info', 'debug', 'trace') and src is not None, f'unexpected runtime diagnostic: {line}')
        else:
            need('descriptor' in expected[:cursor] and 'pre-waves-output words=40960 exact PASS' not in expected[:cursor] and
                 any(p.fullmatch(line) for p in trusted.JIT), f'unexpected device line: {line}')
        if event is not None:
            need(cursor < len(expected) and event == expected[cursor], f'duplicated, missing or misordered milestone: {line}')
            cursor += 1
    need(cursor == len(expected) and not pgd, f'incomplete device log; next {expected[cursor:cursor+1]}')
    return result


def artifacts(run):
    need(run.name=='r1' and run.resolve()==run,'wrong case')
    hashes={}
    def file(p,limit):
        need(p.is_file() and p.resolve()==p and 0<p.stat().st_size<=limit,f'bad file: {p}')
        return p.read_bytes()
    oracle=file(LAB/'.scratch/T121/oracle.bf16',81920)
    # Independent check of every face lane, including both inactive face tails.
    expected=bytearray(81920)
    for n in range(160):
        for col in range(32):
            i=n*256+col//16*128+col%16
            expected[2*i:2*i+2]=struct.pack('<f',(2 if n<110 else -2)*(n+1+col))[2:]
    need(oracle==expected,'wrong oracle')
    for label in labels():
        path=run/(label+'.bf16')
        raw=file(path,81920)
        need(raw==(b'\xc1\x7f'*40960 if label.endswith('-poison') else oracle),'poison/parity/padding mismatch')
        hashes[path.name]=hashlib.sha256(raw).hexdigest()
    trace=run/'paired-ns.csv'
    raw=file(trace,32768)
    need(raw.endswith(b'\n') and b'\r' not in raw,'incomplete trace')
    records=raw.decode('ascii').split('\n')[:-1]
    need(len(records)==201 and records[0]=='trial,first,waves,reuse','bad trace header or sample count')
    stats=json.loads(file(run/'parsed-metrics.json',16384))
    need(stats==check_log(file(run/'device.log',2*1024*1024).decode(),run),'parsed evidence changed')
    samples={a:[] for a in ARMS}
    for i,row in enumerate(records[1:]):
        m=re.fullmatch(rf'{i},{ARMS[i%2]},([1-9][0-9]{{0,11}}),([1-9][0-9]{{0,11}})',row)
        need(m,'wrong trial/order/timing')
        for a,x in zip(ARMS,m.groups()): samples[a].append(int(x))
    need(sum(map(sum,samples.values()))<115_000_000_000,'trace exceeds time bound')
    for a in ARMS:
        ordered=sorted(samples[a])
        need(all(ordered[i]==stats['timing'][a][key] for i,key in ((99,'p50_ns'),(189,'p95_ns'),(197,'p99_ns'))),'rank mismatch')
    delta=[a-b for a,b in zip(samples['waves'],samples['reuse'])]
    saving=statistics.median(delta)
    decision=saving>0 and stats['timing']['reuse']['p95_ns']<=stats['timing']['waves']['p95_ns']
    hashes[trace.name]=digest(trace)
    root=run/'cache/tt-metal'
    need(root.resolve()==root and root.is_dir(),'bad cache root')
    inventory={}
    for path in sorted(root.rglob('*')):
        need(not path.is_symlink(),f'cache symlink {path}')
        if path.is_dir(): continue
        need(path.is_file() and len(inventory)<8192 and path.stat().st_size<=64*1024*1024,'bad cache item')
        inventory[str(path.relative_to(run))]=digest(path)
    variants={}
    roles={'reader','writer','compute'}
    dispatch={'cq_dispatch_subordinate_compute','cq_prefetch','cq_dispatch_subordinate','cq_dispatch','cq_realtime_profiler','cq_realtime_profiler_push'}
    need({p.name for p in root.glob('*/kernels/*')}<=roles|dispatch,'unexpected workload')
    for role in sorted(roles):
        dirs=list(root.glob(f'*/kernels/{role}/*'))
        need(len(dirs)==1 and dirs[0].is_dir(),'unexpected kernel variants')
        p=dirs[0]; variants[role]=str(p.relative_to(run))
        desc=p/'chlkc_descriptors.h'
        need(file(desc,65536)==file(LAB/f'.scratch/T136/kernel_objects/{role}/chlkc_descriptors.h',65536),'descriptor changed')
        if role=='compute':
            need(layout(desc)==8 and '#define DST_SYNC_MODE DstSync::SyncHalf' in desc.read_text(),'geometry/sync')
            wrappers=[(f'chlkc_{s}.cpp',f'trisc{i}',f'#define TRISC_{s.upper()}\n#include "defines_generated.h"\n') for i,s in enumerate(('unpack','math','pack'))]
        else:
            wrappers=[('kernel_includes.hpp','ncrisc' if role=='reader' else 'brisc','')]
        for wrapper,cpu,prefix in wrappers:
            need(file(p/wrapper,1024).decode().splitlines()==(prefix+f'void kernel_main();\n#include "{KERNELS}/{role}.cpp"').splitlines(),'wrong kernel wrapper')
            elf=file(p/cpu/(cpu+'.elf'),64*1024*1024)
            need(len(elf)>=52 and elf[:6]==b'\x7fELF\x01\x01' and elf[18:20]==b'\xf3\x00','missing RISCV ELF')
    return dict(variants=variants,readback_sha256=hashes,jit_sha256=inventory,median_saving_ns=saving,
                waves_first_ns=statistics.median(delta[::2]),reuse_first_ns=statistics.median(delta[1::2]),
                medians_ns={a:statistics.median(samples[a]) for a in ARMS},performance_gate=decision)


def main(args):
    if len(args) == 2 and args[0] == 'log':
        log = Path(args[1]).absolute()
        need(not log.is_symlink() and 0 < log.stat().st_size <= 2*1024*1024, 'bad device log size/path')
        print(json.dumps(check_log(log.read_text(encoding='utf-8', newline=''), log.parent), indent=2))
    elif len(args) == 2 and args[0] == 'artifacts':
        print(json.dumps(artifacts(Path(args[1]).absolute()), indent=2))
    elif len(args) == 3 and args[0] == 'immediate':
        post.immediate(post.health.read_json(Path(args[1])), Path(args[2]))
    elif len(args) == 4 and args[0] == 'postflight':
        postflight(post.health.read_json(Path(args[1])), Path(args[2]), post.evidence.decimal(args[3]))
    else:
        raise ValueError('usage: down_reuse_launch.py {log FILE | artifacts RUN | immediate CASE RUN | postflight CASE RUN EXIT_US}')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, IndexError) as e:
        sys.exit(f'down-only refused: {e}')
