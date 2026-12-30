#!/usr/bin/env python3
"""Compile/link three T145 link-only variants; never execute the physical variant."""
import json
from pathlib import Path
import shlex
import subprocess

LAB = Path(__file__).resolve().parents[2]
TT = LAB.parent.parent / 'FROM-GITHUB/tenstorrent/tt-metal'
BUILD = TT / 'build-arch'
OUT = LAB / '.scratch/T145'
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
    for mode in ('4','8','mse'):
        out = OUT / mode / 'link-only'
        command = [cmd[0], *flags, '-I', OUT/mode, '-DWEIGHT_BITS='+('8' if mode=='8' else '4'), f'-DENCODER="{mode}"', '-std=c++20', '-O2', '-Wall', '-Wextra', '-Wno-unused-parameter',
                   '-Wno-missing-field-initializers', LAB/'probes/fp4_expert/host.cpp',
                   '-o', out, *[f'-L{p}' for p in libs],
                   *[f'-Wl,-rpath,{p}' for p in libs], '-ltt_metal', '-ltt_stl', '-ltt-umd', '-ltracy', '-pthread','-lcrypto']
        command.insert(1, '-DEXPERT_ENABLE_PHYSICAL=1')
        if out.is_symlink():
            raise SystemExit(f'linked output path: {out}')
        print(shlex.join(map(str, command)), flush=True)
        subprocess.run(command, cwd=OUT, check=True)


if __name__ == '__main__':
    main()
