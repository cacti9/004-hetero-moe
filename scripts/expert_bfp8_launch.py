#!/usr/bin/env python3
"""T104 staged expert evidence and inherited T069 reviewed postflight."""
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from gate_overlap_launch import reviewed, trusted, post, need, BDF, digest, postflight

LAB=Path(__file__).resolve().parents[1]
ARMS=('resident','staged')
KERNELS=LAB/'probes/expert_bfp8/kernels'
FROZEN=LAB/'probes/expert_host/kernels'
TIMING=re.compile(r'(resident|staged) first_ns=([1-9][0-9]*) warmups=10 samples=200 p50_ns=([1-9][0-9]*) p95_ns=([1-9][0-9]*) p99_ns=([1-9][0-9]*)')
GRID = 'live grid verified: 11x10 (110 distinct TENSIX workers; 110+50 down waves)'
BUILD = 'expert: two five-workload M8 chains (HiFi4, FP32 destination, BF16 stage boundaries)'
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


def case(run):
    need(re.fullmatch(r'r[1248]',run.name),'wrong row directory')
    return int(run.name[1:])


def check_log(text, run):
    rows=case(run)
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
    built=f'expert BFP8_B 1088 M8 group8 depth8 full activation bridge rows={rows}'
    plain=[GRID,BUILD,built,DRAIN,CLOSE,RELEASE]
    expected=['open','dram-off','descriptor',GRID,BUILD,built]
    for phase in ('pre','post'):
        read=f'{phase} readbacks resident staged'
        parity=f'{phase} parity PASS'
        plain.extend([read,parity])
        expected.extend([read,*STAGES,*STAGES,parity])
    integrity='staged pack/read/scatter intact first=1 warmups=10 samples=200'
    plain.append(integrity)
    expected.extend([integrity,*ARMS,DRAIN,CLOSE,RELEASE,'umd-closing','umd-closed','umd-destroying','umd-destroyed'])
    result=dict(rows=rows,grid='11x10',physical_index=1,bdf=BDF,timing={},metrics=[])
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
        elif match := METRIC.fullmatch(line):
            event=match[1]
            need(f' packed rows={rows} ' in line,'wrong row')
            rel,worst,cos,err=map(float,match.group(2,3,4,5))
            limit,min_cos,max_abs=STAGES[event]
            need((rows!=1 or rel==worst) and 0<=rel<=worst<=limit and min_cos<=cos<=1 and 0<=err<=max_abs,'bad stage metrics')
            result['metrics'].append(dict(stage=event,**dict(zip(FIELDS,(rel,worst,cos,err)))))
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
            need('descriptor' in expected[:cursor] and 'pre readbacks resident staged' not in expected[:cursor] and
                 any(p.fullmatch(line) for p in trusted.JIT), f'unexpected device line: {line}')
        if event is not None:
            need(cursor < len(expected) and event == expected[cursor], f'duplicated, missing or misordered milestone: {line}')
            cursor += 1
    need(cursor == len(expected) and not pgd, f'incomplete device log; next {expected[cursor:cursor+1]}')
    m=result['metrics']
    need(m[:4]*4==m,'metrics differ despite parity')
    return result


def packed_check(stage,rows,compact):
    # Decode the two compact faces independently of the host's untilize.
    ref=(LAB/f'.scratch/T104/fixture/{stage}-packed-r{rows}.bf16').read_bytes()
    width=5120 if stage=='output' else 2304
    limit,cos_min,err_max=STAGES[stage]
    def value(data,index):
        return struct.unpack('<f',b'\0\0'+data[2*index:2*index+2])[0]
    for r in range(rows):
        aa=bb=ab=delta=0.
        for c in range(width):
            a=value(ref,r*width+c)
            b=value(compact,(c//16)*128+r*16+c%16)
            need(abs(a-b)<=err_max,'raw absolute error')
            aa+=a*a; bb+=b*b; ab+=a*b; delta+=(a-b)**2
        need(aa>0 and bb>0 and math.sqrt(delta/aa)<=limit and ab/math.sqrt(aa*bb)>=cos_min,'raw row error')


def layout(desc):
    text = desc.read_text()
    entries = {}
    for key, data in reviewed.gate.ARRAY.findall(text):
        vals = [int(v.strip(), 0) for v in data.split(',') if v.strip()]
        need(len(vals) == 64 and (key not in entries or entries[key] == vals), 'invalid JIT CB array')
        entries[key] = vals
    def want(key, v):
        need(isinstance(entries.get(key), list) and [entries[key][i] for i in (0, 1, 16)] == v,
             f'unexpected JIT CB descriptor {key} in {desc}')
    m = entries['unpack_tile_r_dim'][0]
    need(m in (8, 32), 'unexpected physical height in JIT descriptor')
    fr = min(m, 16)
    for side in ('unpack', 'pack'):
        for attr, v in {'tile_r_dim': [m,32,m], 'tile_c_dim': [32,32,32], 'tile_size': [m*64,1088,m*64],
                        'partial_face': [int(m==8),0,int(m==8)], 'tile_face_r_dim': [fr,16,fr],
                        'tile_num_faces': [m//fr*2,4,m//fr*2], 'num_faces_r_dim': [m//fr,2,m//fr],
                        'num_faces_c_dim': [2,2,2]}.items():
            want(f'{side}_{attr}', v)
    want('unpack_src_format', [5,6,5]); want('unpack_dst_format', [5,6,5]); want('pack_dst_format', [5,6,5])
    need('static_cast<ckernel::MathFidelity>(4)' in text and 'constexpr bool DST_ACCUM_MODE = true;' in text,
         'JIT precision differs from HiFi4/FP32')
    return m


def artifacts(run):
    rows=case(run)
    hashes={}
    for stage in STAGES:
        tiles=160 if stage=='output' else 72
        reference=None
        for phase in ('pre','post'):
            for arm in ARMS:
                path=run/f'{phase}-{arm}-{stage}.bf16'
                need(path.is_file() and not path.is_symlink() and path.stat().st_size==tiles*512,'bad raw tile count')
                raw=path.read_bytes()
                hashes[path.name]=hashlib.sha256(raw).hexdigest()
                for i,(v,) in enumerate(struct.iter_unpack('<H',raw)):
                    r=i//16%8
                    need(v&0x7f80!=0x7f80 and (r<rows or v&0x7fff==0),'bad nonfinite or padding')
                if reference is None:
                    reference=raw
                    packed_check(stage,rows,raw)
                need(reference==raw,'raw peer or pre/post mismatch')
        if stage=='output':
            # Independent unweighted FP32 widening, preserving all 48 slots.
            expected=bytearray(struct.pack('<f',-1234567.)*(8*6*5120))
            for r,dest in enumerate((34,6,47,20,3,37,12,29)[:rows]):
                for c in range(5120):
                    offset=2*((c//16)*128+r*16+c%16)
                    start=(dest*5120+c)*4
                    expected[start:start+4]=b'\0\0'+reference[offset:offset+2]
            for phase in ('pre','post'):
                path=run/f'{phase}-scatter.f32'
                need(path.is_file() and not path.is_symlink() and path.stat().st_size==len(expected)
                     and path.read_bytes()==expected,'wrong scatter bits or clobbered unowned slot')
                hashes[path.name]=digest(path)
    trace = run / 'paired-ns.csv'
    parsed = run / 'parsed-metrics.json'
    need(trace.is_file() and not trace.is_symlink() and trace.stat().st_size < 32768, 'bad paired trace')
    records = trace.read_text().splitlines()
    need(len(records) == 201 and records[0] == 'trial,resident,staged', 'wrong sample count or paired trace header')
    stats = json.loads(parsed.read_text())['timing']
    samples = {a: [] for a in ARMS}
    for i, row in enumerate(records[1:]):
        m = re.fullmatch(r'([0-9]+),([1-9][0-9]*),([1-9][0-9]*)', row)
        need(m is not None and m[1] == str(i), 'invalid paired timing or sequence')
        for arm, v in zip(ARMS, m.groups()[1:]):
            samples[arm].append(int(v))
    for arm in ARMS:
        ordered = sorted(samples[arm])
        need(all(ordered[i] == stats[arm][key] for i, key in ((99,'p50_ns'),(189,'p95_ns'),(197,'p99_ns'))),
             'paired timings do not reproduce percentiles')
    hashes[trace.name] = digest(trace)
    root = run / 'cache/tt-metal'
    need(root.resolve() == root and root.is_dir(), 'missing/noncanonical JIT cache')
    variants={}
    for role in ('compute','reader','writer','activation_reader'):
        need(not list(root.glob(f'*/kernels/{role}/*')),'unexpected M32 workload')
    for role,count in {'compute_g8d8':2,'activation_compute':1,'reader_g8d8':1,'writer8':1,'bridge_reader':1,'bridge_writer':1}.items():
        dirs=sorted(root.glob(f'*/kernels/{role}/*'))
        need(len(dirs)==count,f'wrong JIT count {role}')
        variants[role]=[str(p.relative_to(run)) for p in dirs]
        src=(FROZEN if role=='activation_compute' else KERNELS)/(role+'.cpp')
        for p in dirs:
            if 'compute' in role:
                desc=p/'chlkc_descriptors.h'
                if role=='activation_compute':
                    need(digest(desc)=='f9d35d18e3549d92ebf3953ff428dcc0877226ec98e82c833d750d05b28f27b6','activation descriptor changed')
                else:
                    need(layout(desc)==8,'wrong matmul geometry')
                wrappers=[(f'chlkc_{stage}.cpp',f'trisc{n}') for n,stage in enumerate(('unpack','math','pack'))]
            else:
                wrappers=[('kernel_includes.hpp','ncrisc' if 'reader' in role else 'brisc')]
            for wrapper,cpu in wrappers:
                need(f'#include "{src}"' in (p/wrapper).read_text().splitlines(),'wrong kernel identity')
                elf=p/cpu/(cpu+'.elf')
                need(elf.is_file() and elf.stat().st_size>0,'missing JIT ELF')
    inventory = {}
    for path in sorted(root.rglob('*')):
        need(not path.is_symlink(), f'symlink in runtime JIT cache: {path}')
        if path.is_dir():
            continue
        need(path.is_file() and len(inventory) < 8192 and path.stat().st_size <= 64*1024*1024, f'unexpected JIT artifact: {path}')
        inventory[str(path.relative_to(run))] = digest(path)
    return dict(variants=variants, readback_sha256=hashes, jit_sha256=inventory)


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
        raise ValueError('usage: expert_bfp8_launch.py {log FILE | artifacts RUN | immediate CASE RUN | postflight CASE RUN EXIT_US}')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, IndexError) as e:
        sys.exit(f'expert staged refused: {e}')
