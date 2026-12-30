#!/usr/bin/env python3
"""Compile/link both T060 host variants; never execute the physical variant."""
import json
from pathlib import Path
import shlex
import subprocess

LAB = Path(__file__).resolve().parents[2]
TT = LAB.parent.parent / 'FROM-GITHUB/tenstorrent/tt-metal'
BUILD = TT / 'build-arch'
OUT = LAB / '.scratch/T060'
PIN = 'cbd2992f8c73d2f440aa67626cb841eb1510b814'


def main():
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
    for mode in ('offline','physical'):
        out = OUT / f'gate_m8_{mode}'
        command = [cmd[0], *flags, '-std=c++20', '-O2', '-Wall', '-Wextra', '-Wno-unused-parameter',
                   '-Wno-missing-field-initializers', LAB/'probes/gate_m8_launch/host.cpp',
                   LAB/'probes/gate_m8/oracle.cpp', '-o', out, *[f'-L{p}' for p in libs],
                   *[f'-Wl,-rpath,{p}' for p in libs], '-ltt_metal', '-ltt_stl', '-ltt-umd', '-ltracy', '-pthread']
        if mode == 'physical':
            command.insert(1, '-DGATE_M8_PHYSICAL=1')
        if out.is_symlink():
            raise SystemExit(f'linked output path: {out}')
        print(shlex.join(map(str, command)), flush=True)
        subprocess.run(command, cwd=OUT, check=True)


if __name__ == '__main__':
    main()
