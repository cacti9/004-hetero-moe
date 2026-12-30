#!/usr/bin/env python3
"""Compile unlinked BH kernel objects, using modeled descriptors from the frozen T039 capture."""
import re
from pathlib import Path
import shlex
import subprocess

LAB = Path(__file__).resolve().parents[2]
TT = LAB.parent.parent / 'FROM-GITHUB/tenstorrent/tt-metal'
OUT = LAB / '.scratch/T059/kernel_objects'
SRC = LAB / 'probes/gate_m8/kernels'
CAPTURE = LAB / '.scratch/expert-bench-launch/authorized-benchmark/r1/cache/tt-metal'
FW = TT / 'tt_metal/hw/firmware/src/tt-1xx'
CC = TT / 'runtime/sfpi/compiler/bin/riscv-tt-elf-g++'
ARRAY = re.compile(r'(\b(\w+)\[64\]\s*=\s*\{)([^}]+)(\};)')


def values(payload):
    return [int(v.strip(), 0) for v in payload.split(',') if v.strip()]


def descriptor(kind, m):
    candidates = sorted(CAPTURE.glob(f'*/kernels/{kind}/*/chlkc_descriptors.h'))
    for p in candidates:
        text = p.read_text()
        arrays = {a[2]: values(a[3]) for a in ARRAY.finditer(text)}
        if arrays.get('unpack_src_format', [])[0:2] == [5, 15] and arrays['unpack_tile_size'][0:2] == [2048, 320]:
            break
    else:
        raise RuntimeError(f'missing captured BFP2 gate-shaped {kind} descriptors')
    if not all(v[0] == v[16] for name, v in arrays.items() if name not in ('unpack_src_format', 'unpack_dst_format', 'pack_src_format', 'pack_dst_format')):
        raise RuntimeError(f'unexpected input and output geometry discrepancy in {p}')
    if m == 32:
        return text, p
    changes = {'tile_num_faces': (4, 2), 'partial_face': (0, 1), 'tile_face_r_dim': (16, 8),
               'tile_r_dim': (32, 8), 'tile_size': (2048, 512), 'num_faces_r_dim': (2, 1)}
    touched = set()

    def short(a):
        attr = a[2].split('_', maxsplit=1)[1]
        if attr not in changes:
            return a[0]
        v = values(a[3]); old, new = changes[attr]
        if len(v) != 64 or v[0] != old or v[16] != old:
            raise RuntimeError(f'unexpected full geometry in {a[2]} ({p})')
        touched.add(a[2]); v[0] = v[16] = new
        return f'{a[1]} {", ".join(map(str, v))} {a[4]}'

    edited = ARRAY.sub(short, text)
    required = {f'{side}_{attr}' for side in ('unpack', 'pack') for attr in changes}
    if touched != required:
        raise RuntimeError(f'incomplete geometry model for {p}: {touched}')
    return edited, p


INCLUDES = [f'-I{TT / p}' for p in (
    '.', 'tt_metal/hw/inc', 'tt_metal/tt-llk/common', 'tt_metal/tt-llk/tools/include',
    'tt_metal/hostdevcommon/api', 'tt_metal/api', 'tt_metal/hw/ckernels/blackhole/metal/common',
    'tt_metal/hw/ckernels/blackhole/metal/llk_io', 'tt_metal/hw/inc/internal/tt-1xx',
    'tt_metal/hw/inc/internal/tt-1xx/blackhole', 'tt_metal/hw/inc/internal/tt-1xx/blackhole/blackhole_defines',
    'tt_metal/hw/inc/internal/tt-1xx/blackhole/noc', 'tt_metal/tt-llk/tt_llk_blackhole/common/inc',
    'tt_metal/tt-llk/tt_llk_blackhole/llk_lib', 'tt_metal/tt-llk/tt_llk_blackhole/llk_lib/hal',
    'tt_metal/hw/firmware/src/tt-1xx', 'tt_metal/hw/ckernels/blackhole/metal/llk_api',
    'tt_metal/hw/ckernels/blackhole/metal/llk_api/llk_sfpu', 'runtime/sfpi/include')]
FLAGS = '''-O2 -std=c++17 -ftt-nttp -ftt-constinit -ftt-consteval -ftt-no-dyninit -ffast-math
-fno-finite-math-only -fsigned-zeros -fno-associative-math -fno-exceptions -fno-rtti -fno-use-cxa-atexit
-Wall -Werror -Wno-error=deprecated-declarations -Wno-error=multistatement-macros -Wno-error=parentheses
-Wno-error=unused-but-set-variable -Wno-unused-variable -Wno-unused-function --param=min-pagesize=0
-DIS_NOT_POW2_NUM_L1_BANKS=1 -DLOG_BASE_2_OF_NUM_DRAM_BANKS=3 -DNUM_DRAM_BANKS=8 -DNUM_L1_BANKS=110
-DPCIE_NOC_X=19 -DPCIE_NOC_Y=24 -DTENSIX_FIRMWARE -DLOCAL_MEM_EN=0 -DL1_ECC_HALT
-DPROGRAMMABLE_CORE_TYPE=0 -DARCH_BLACKHOLE -DKERNEL_BUILD -DNOC_MODE=0 -DDISPATCH_MESSAGE_ADDR=4290184248'''.split()


def compile_obj(work, obj, source, flags):
    cmd = [CC, *FLAGS, *INCLUDES, f'-I{work}', *flags, '-c', '-o', work / obj, FW / source]
    print(shlex.join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True, cwd=work)
    print(f'PASS {work.relative_to(OUT)}/{obj}', flush=True)


def main():
    for m in (32, 8):
        page = m * 64
        for kind, risc, cpu, ctas in (('reader', 'ncrisc', 1, f'2,{page},2,320'), ('writer', 'brisc', 0, f'2,{page}')):
            work = OUT / f'm{m}/{kind}'
            work.mkdir(parents=True, exist_ok=True)
            desc, source = descriptor(kind, m)
            print(f'{work.relative_to(OUT)} base descriptors: {source.relative_to(LAB)}', flush=True)
            (work / 'chlkc_descriptors.h').write_text(desc)
            (work / 'kernel_includes.hpp').write_text(f'void kernel_main();\n#include "{SRC / (kind + ".cpp")}"\n')
            compile_obj(work, risc + 'k.o', risc + 'k.cc', ['-mcpu=tt-bh', '-fno-tree-loop-distribute-patterns',
                f'-DPROCESSOR_INDEX={cpu}', f'-DCOMPILE_FOR_{risc.upper()}', f'-DNOC_INDEX={cpu}', f'-DKERNEL_COMPILE_TIME_ARGS={ctas}'])
        desc, source = descriptor('compute', m)
        for kt in (1, 160):
            work = OUT / f'm{m}/kt{kt}'
            work.mkdir(parents=True, exist_ok=True)
            print(f'{work.relative_to(OUT)} base descriptors: {source.relative_to(LAB)}', flush=True)
            (work / 'chlkc_descriptors.h').write_text(desc)
            (work / 'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
            for cpu, stage in enumerate(('UNPACK', 'MATH', 'PACK')):
                wrapper = work / f'chlkc_{stage.lower()}.cpp'
                wrapper.write_text(f'#define TRISC_{stage}\n#include "defines_generated.h"\nvoid kernel_main();\n#include "{SRC / "compute.cpp"}"\n')
                compile_obj(work, f'trisc{cpu}.o', 'trisck.cc', ['-mcpu=tt-bh-tensix', f'-DPROCESSOR_INDEX={cpu}',
                    f'-DCOMPILE_FOR_TRISC={cpu}', f'-DUCK_CHLKC_{stage}', f'-DTRISC_NS=trisc{cpu}',
                    f'-DKERNEL_COMPILE_TIME_ARGS={kt}', f'-DCHLKC_KERNEL_PATH="{wrapper}"'])
    print('All 16 unlinked Blackhole kernel objects built (4 data movement, 12 compute).', flush=True)


if __name__ == '__main__':
    main()
