#!/usr/bin/env python3
"""Host build and frozen fixture integrity check (invoked only in offline.sh)."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

LAB = Path(__file__).resolve().parents[2]
TT = LAB.parent.parent / 'FROM-GITHUB/tenstorrent/tt-metal'
BUILD = TT / 'build-arch'
OUT = LAB / '.scratch/T059'
SOURCES = LAB / 'probes/gate_m8'
PIN = 'cbd2992f8c73d2f440aa67626cb841eb1510b814'
MANIFEST = 'e5984b3ef08dc168d0bc7c921deb11b86fb7ed9145c8ed455a14031639dc119e'


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def execute(cmd):
    print(shlex.join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True, cwd=OUT)


def main():
    head = subprocess.check_output(['git', '--no-optional-locks', '-C', TT, 'rev-parse', 'HEAD'], text=True).strip()
    if head != PIN:
        raise SystemExit(f'Metalium HEAD changed: {head}')
    fixture = LAB / '.scratch/T022'
    manifest = fixture / 'manifest.json'
    if sha(manifest) != MANIFEST:
        raise SystemExit('unexpected T022 manifest digest')
    table = json.loads(manifest.read_text())['files']
    names = ['gate.bfp2'] + [name for r in (1, 2, 4, 8) for name in (f'input-r{r}.bf16', f'oracle-packed-r{r}.f32')]
    for name in names:
        p = fixture / name
        digest = sha(p)
        if p.stat().st_size != table[name]['bytes'] or digest != table[name]['sha256']:
            raise SystemExit(f'fixture changed: {name}')
        print(f'T022 {name} {digest}', flush=True)
    db = BUILD / 'compile_commands.json'
    lib = BUILD / 'tt_metal/libtt_metal.so'
    print(f'Metalium {head}; compile_commands {sha(db)}; libtt_metal {sha(lib)}', flush=True)
    entry = next(x for x in json.loads(db.read_text()) if x['file'].endswith('/matmul_single_core.cpp'))
    cmd = shlex.split(entry['command'])
    flags = []
    i = 1
    while i < len(cmd):
        arg = cmd[i]
        if arg in ('-D', '-I', '-isystem'):
            flags += cmd[i:i+2]
            i += 2
            continue
        if arg.startswith(('-D', '-I')):
            flags.append(arg)
        i += 1
    libs = [BUILD / 'tt_metal', BUILD / 'tt_stl', BUILD / 'lib', BUILD / 'tt_metal/third_party/umd/lib']
    execute([cmd[0], *flags, '-std=c++20', '-O2', '-Wall', '-Wextra', '-Wno-unused-parameter', '-Wno-missing-field-initializers',
             *(SOURCES / f for f in ('main.cpp', 'oracle.cpp', 'device.cpp')), '-o', OUT / 'gate_m8_offline',
             *[f'-L{p}' for p in libs], *[f'-Wl,-rpath,{p}' for p in libs],
             '-ltt_metal', '-ltt_stl', '-ltt-umd', '-ltracy', '-pthread'])


if __name__ == '__main__':
    main()
