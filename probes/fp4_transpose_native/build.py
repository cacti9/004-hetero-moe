#!/usr/bin/env python3
"""Compile/link one T188 diagnostic; never execute the physical variant."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

LAB = Path(__file__).resolve().parents[2]
TT = LAB.parent.parent / 'FROM-GITHUB/tenstorrent/tt-metal'
BUILD = TT / 'build-arch'
OUT = LAB / '.scratch/T188'
PIN = 'cbd2992f8c73d2f440aa67626cb841eb1510b814'


def main():
    if OUT.resolve()!=OUT or any((OUT/name).exists() or (OUT/name).is_symlink() for name in ('launch.sha256','case-inputs.sha256')):
        raise SystemExit('refusing noncanonical or sealed output directory')
    head = subprocess.check_output(['git','--no-optional-locks','-C',TT,'rev-parse','HEAD'], text=True).strip()
    if head != PIN:
        raise SystemExit(f'unexpected checkout {head}')
    db = json.loads((BUILD / 'compile_commands.json').read_text())
    cmd = shlex.split(next(x['command'] for x in db if x['file'].endswith('/matmul_single_core.cpp')))
    flags = []
    i = 1
    while i < len(cmd):
        arg = cmd[i]
        if arg in ('-D','-I','-isystem'):
            flags += cmd[i:i+2]; i += 2; continue
        if arg.startswith(('-D','-I')):
            flags.append(arg)
        i += 1
    libs = [BUILD/'tt_metal', BUILD/'tt_stl', BUILD/'lib', BUILD/'tt_metal/third_party/umd/lib']
    src = LAB/'probes/fp4_transpose_native'
    names = {'compute_g8d8.cpp','compute_impl.hpp','protocol.hpp','reader_g8d8.cpp','reader_impl.hpp','writer8.cpp'}
    if {f.name for f in (src/'kernels').iterdir()} != names:
        raise SystemExit('unexpected kernel set')
    with (OUT/'pins.inc').open('x') as pin:
        for name in sorted(names):
            path = src/'kernels'/name
            if path.is_symlink():
                raise SystemExit('linked kernel')
            data = path.read_bytes()
            print('{"%s", %d, "%s"},'%(name,len(data),hashlib.sha256(data).hexdigest()), file=pin)
    out = OUT/'link-only'
    if out.exists() or out.is_symlink():
        raise SystemExit('existing output')
    command = [cmd[0], *flags, '-I', OUT, '-std=c++20', '-O2', '-Wall', '-Wextra', '-Wno-unused-parameter',
               '-Wno-missing-field-initializers', src/'host.cpp', '-o', out, *[f'-L{p}' for p in libs],
               *[f'-Wl,-rpath,{p}' for p in libs], '-ltt_metal', '-ltt_stl', '-ltt-umd', '-ltracy', '-pthread','-lcrypto']
    print(shlex.join(map(str, command)), flush=True)
    subprocess.run(command, cwd=OUT, check=True)


if __name__ == '__main__':
    main()
