#!/usr/bin/env python3
"""Offline Blackhole RISC-V cross-compilation check for reader, writer, and FP32-dest compute kernels."""
from pathlib import Path
import subprocess
import sys


def make_chlkc_descriptors(cb1_fmt: int, cb1_size: int, cb1_pack_src: int,
                           math_fidelity: int, dst_accum_mode: bool) -> str:
    """Emit a Blackhole chlkc_descriptors.h matching tt_metal/jit_build/genfiles.cpp + data_format.cpp."""
    u_src = [255] * 64
    u_dst = [255] * 64
    p_src = [255] * 64
    p_dst = [255] * 64
    tsize = [1088] * 64
    u_src[0] = u_dst[0] = p_src[0] = p_dst[0] = 5  # Float16_b
    u_src[1] = u_dst[1] = p_dst[1] = cb1_fmt
    p_src[1] = cb1_pack_src
    u_src[16] = u_dst[16] = p_src[16] = p_dst[16] = 5  # Float16_b (pack_src=Float16_b for BH FP32 dest)
    tsize[0] = 2048
    tsize[1] = cb1_size
    tsize[16] = 2048

    def arr(vals):
        return ','.join(str(x) for x in vals)

    ones = lambda v: ','.join([str(v)] * 64)
    return f"""#pragma once
#if defined(UCK_CHLKC_MATH) || defined(UCK_CHLKC_PACK) || defined(UCK_CHLKC_UNPACK) || defined(UCK_CHLKC_ISOLATE_SFPU)
#include "llk_defs.h"
constexpr ckernel::MathFidelity MATH_FIDELITY = static_cast<ckernel::MathFidelity>({math_fidelity});
constexpr bool APPROX = false;
#endif
#if !defined(UCK_CHLKC_PACK)
constexpr uint8_t unpack_src_format[64] = {{ {arr(u_src)} }};
constexpr uint8_t unpack_dst_format[64] = {{ {arr(u_dst)} }};
constexpr uint8_t unpack_tile_num_faces[64] = {{ {ones(4)} }};
constexpr uint8_t unpack_partial_face[64] = {{ {ones(0)} }};
constexpr uint8_t unpack_tile_face_r_dim[64] = {{ {ones(16)} }};
constexpr uint8_t unpack_narrow_tile[64] = {{ {ones(0)} }};
constexpr uint8_t unpack_tile_r_dim[64] = {{ {ones(32)} }};
constexpr uint8_t unpack_tile_c_dim[64] = {{ {ones(32)} }};
constexpr uint16_t unpack_tile_size[64] = {{ {arr(tsize)} }};
constexpr uint8_t unpack_num_faces_r_dim[64] = {{ {ones(2)} }};
constexpr uint8_t unpack_num_faces_c_dim[64] = {{ {ones(2)} }};
#endif
#if !defined(UCK_CHLKC_MATH) && !defined(UCK_CHLKC_UNPACK)
constexpr unsigned char pack_src_format[64] = {{ {arr(p_src)} }};
constexpr unsigned char pack_dst_format[64] = {{ {arr(p_dst)} }};
constexpr uint8_t pack_tile_num_faces[64] = {{ {ones(4)} }};
constexpr uint8_t pack_partial_face[64] = {{ {ones(0)} }};
constexpr uint8_t pack_tile_face_r_dim[64] = {{ {ones(16)} }};
constexpr uint8_t pack_narrow_tile[64] = {{ {ones(0)} }};
constexpr uint8_t pack_tile_r_dim[64] = {{ {ones(32)} }};
constexpr uint8_t pack_tile_c_dim[64] = {{ {ones(32)} }};
constexpr uint16_t pack_tile_size[64] = {{ {arr(tsize)} }};
constexpr uint8_t pack_num_faces_r_dim[64] = {{ {ones(2)} }};
constexpr uint8_t pack_num_faces_c_dim[64] = {{ {ones(2)} }};
#if defined(UCK_CHLKC_PACK)
constexpr uint8_t unpack_src_format[64] = {{ {arr(u_src)} }};
#endif
#endif
#if defined(UCK_CHLKC_MATH) || defined(UCK_CHLKC_PACK) || defined(UCK_CHLKC_UNPACK) || defined(UCK_CHLKC_ISOLATE_SFPU)
constexpr bool DST_ACCUM_MODE = {'true' if dst_accum_mode else 'false'};
#define DST_SYNC_MODE DstSync::SyncHalf
#endif
"""


def run_compile(label: str, cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    print(f'[{label}] rc={res.returncode}', flush=True)
    if res.stdout:
        print(res.stdout, flush=True)
    if res.stderr:
        print(res.stderr, flush=True)
    if res.returncode != 0:
        sys.exit(f'cross-compilation failed for {label}')


def main() -> int:
    lab = Path(__file__).resolve().parents[2]
    tt = Path('/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal')
    work = lab / '.scratch/full-expert/kernel_cross_compile'
    work.mkdir(parents=True, exist_ok=True)
    kernels = lab / 'probes/full_expert/kernels'
    compiler = tt / 'runtime/sfpi/compiler/bin/riscv-tt-elf-g++'

    base_includes = [
        f'-I{tt}',
        f'-I{tt}/tt_metal/hw/inc',
        f'-I{tt}/tt_metal/tt-llk/common',
        f'-I{tt}/tt_metal/tt-llk/tools/include',
        f'-I{tt}/tt_metal/hostdevcommon/api',
        f'-I{tt}/tt_metal/api',
        f'-I{tt}/tt_metal/hw/ckernels/blackhole/metal/common',
        f'-I{tt}/tt_metal/hw/ckernels/blackhole/metal/llk_io',
        f'-I{tt}/tt_metal/hw/inc/internal/tt-1xx',
        f'-I{tt}/tt_metal/hw/inc/internal/tt-1xx/blackhole',
        f'-I{tt}/tt_metal/hw/inc/internal/tt-1xx/blackhole/blackhole_defines',
        f'-I{tt}/tt_metal/hw/inc/internal/tt-1xx/blackhole/noc',
        f'-I{tt}/tt_metal/tt-llk/tt_llk_blackhole/common/inc',
        f'-I{tt}/tt_metal/tt-llk/tt_llk_blackhole/llk_lib',
        f'-I{tt}/tt_metal/tt-llk/tt_llk_blackhole/llk_lib/hal',
        f'-I{tt}/tt_metal/hw/firmware/src/tt-1xx',
    ]
    compute_extra_includes = [
        f'-I{tt}/tt_metal/hw/ckernels/blackhole/metal/llk_api',
        f'-I{tt}/tt_metal/hw/ckernels/blackhole/metal/llk_api/llk_sfpu',
        f'-I{tt}/runtime/sfpi/include',
    ]
    common_flags = [
        '-O2', '-std=c++17', '-ftt-nttp', '-ftt-constinit', '-ftt-consteval', '-ftt-no-dyninit',
        '-ffast-math', '-fno-finite-math-only', '-fsigned-zeros', '-fno-associative-math',
        '-fno-exceptions', '-fno-rtti', '-fno-use-cxa-atexit',
        '-Wall', '-Werror', '-Wno-error=deprecated-declarations', '-Wno-error=multistatement-macros',
        '-Wno-error=parentheses', '-Wno-error=unused-but-set-variable', '-Wno-unused-variable',
        '-Wno-unused-function', '--param=min-pagesize=0',
        '-DIS_NOT_POW2_NUM_L1_BANKS=1', '-DLOG_BASE_2_OF_NUM_DRAM_BANKS=3',
        '-DNUM_DRAM_BANKS=8', '-DNUM_L1_BANKS=110', '-DPCIE_NOC_X=19', '-DPCIE_NOC_Y=24',
        '-DTENSIX_FIRMWARE', '-DLOCAL_MEM_EN=0', '-DL1_ECC_HALT',
        '-DPROGRAMMABLE_CORE_TYPE=0', '-DARCH_BLACKHOLE', '-DKERNEL_BUILD', '-DNOC_MODE=0',
        '-DDISPATCH_MESSAGE_ADDR=4290184248',
    ]

    # 1. Reader (NCRISC) for BF16 control and mixed BFP2_B
    for tag, cb1_fmt, cb1_size, cb1_psrc, ctas in [
        ('reader_control_ncrisc', 5, 2048, 5, '2,2048,2,2048'),
        ('reader_mixed_ncrisc', 15, 320, 6, '2,2048,2,320'),
        ('activation_reader_ncrisc', 5, 2048, 5, '2,2048,2,2048'),
    ]:
        d = work / tag
        d.mkdir(exist_ok=True)
        (d / 'chlkc_descriptors.h').write_text(make_chlkc_descriptors(cb1_fmt, cb1_size, cb1_psrc, 255, True))
        (d / 'kernel_includes.hpp').write_text(f'void kernel_main();\n#include "{kernels}/{"activation_reader.cpp" if tag.startswith("activation") else "reader.cpp"}"\n')
        cmd = [
            str(compiler), *common_flags, '-mcpu=tt-bh', '-fno-tree-loop-distribute-patterns',
            *base_includes, f'-I{d}',
            '-DPROCESSOR_INDEX=1', '-DCOMPILE_FOR_NCRISC', '-DNOC_INDEX=1',
            f'-DKERNEL_COMPILE_TIME_ARGS={ctas}',
            '-c', '-o', str(d / 'ncrisck.o'),
            str(tt / 'tt_metal/hw/firmware/src/tt-1xx/ncrisck.cc'),
        ]
        run_compile(tag, cmd)

    # 2. Writer (BRISC)
    d = work / 'writer_brisc'
    d.mkdir(exist_ok=True)
    (d / 'chlkc_descriptors.h').write_text(make_chlkc_descriptors(15, 320, 6, 255, True))
    (d / 'kernel_includes.hpp').write_text(f'void kernel_main();\n#include "{kernels}/writer.cpp"\n')
    cmd = [
        str(compiler), *common_flags, '-mcpu=tt-bh', '-fno-tree-loop-distribute-patterns',
        *base_includes, f'-I{d}',
        '-DPROCESSOR_INDEX=0', '-DCOMPILE_FOR_BRISC', '-DNOC_INDEX=0',
        '-DKERNEL_COMPILE_TIME_ARGS=2,2048',
        '-c', '-o', str(d / 'brisck.o'),
        str(tt / 'tt_metal/hw/firmware/src/tt-1xx/brisck.cc'),
    ]
    run_compile('writer_brisc', cmd)

    # 3. Compute (TRISC0=UNPACK, TRISC1=MATH, TRISC2=PACK) with DST_ACCUM_MODE=true & HiFi4
    #    for BOTH BF16 control and mixed BFP2_B
    trisc_specs = [
        ('trisc0_unpack', 0, 'TRISC_UNPACK', 'UCK_CHLKC_UNPACK', 'chlkc_unpack.cpp'),
        ('trisc1_math', 1, 'TRISC_MATH', 'UCK_CHLKC_MATH', 'chlkc_math.cpp'),
        ('trisc2_pack', 2, 'TRISC_PACK', 'UCK_CHLKC_PACK', 'chlkc_pack.cpp'),
    ]
    for variant, cb1_fmt, cb1_size, cb1_psrc in [
        ('compute_control_fp32acc', 5, 2048, 5),
        ('compute_mixed_fp32acc', 15, 320, 6),
        ('activation_fp32acc', 5, 2048, 5),
    ]:
        d = work / variant
        d.mkdir(exist_ok=True)
        (d / 'defines_generated.h').write_text('#pragma once\n#define NOC_MODE 0\n')
        (d / 'chlkc_descriptors.h').write_text(make_chlkc_descriptors(cb1_fmt, cb1_size, cb1_psrc, 4, True))
        for tname, tid, trisc_macro, uck_macro, wrapper in trisc_specs:
            (d / wrapper).write_text(
                f'#define {trisc_macro}\n#include "defines_generated.h"\n'
                f'void kernel_main();\n#include "{kernels}/{"activation_compute.cpp" if variant.startswith("activation") else "compute.cpp"}"\n'
            )
            cmd = [
                str(compiler), *common_flags, '-mcpu=tt-bh-tensix',
                *base_includes, *compute_extra_includes, f'-I{d}',
                f'-DPROCESSOR_INDEX={tid}', f'-DCOMPILE_FOR_TRISC={tid}',
                f'-D{uck_macro}', f'-DTRISC_NS=trisc{tid}',
                '-DKERNEL_COMPILE_TIME_ARGS=1,160,1',
                f'-DCHLKC_KERNEL_PATH="{d / wrapper}"',
                '-c', '-o', str(d / f'{tname}.o'),
                str(tt / 'tt_metal/hw/firmware/src/tt-1xx/trisck.cc'),
            ]
            run_compile(f'{variant}_{tname}', cmd)

    print('All 13 Blackhole RISC-V kernel object builds passed (DST_ACCUM_MODE=true, HiFi4).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
