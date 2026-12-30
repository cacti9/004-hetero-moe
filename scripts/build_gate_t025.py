#!/usr/bin/env python3
"""Build T025 offline-only and physical-gated host ELFs inside a device-free sandbox."""
import json
from pathlib import Path
import shlex
import subprocess
import sys


def main() -> int:
    if sys.argv[1:] not in (['--offline'], ['--physical']):
        sys.exit('usage: build_gate_t025.py {--offline | --physical}')
    mode = sys.argv[1]

    lab = Path(__file__).resolve().parents[1]
    out = lab / '.scratch/T025'
    tt = Path('/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal')
    build = tt / 'build-arch'
    src = lab / 'probes/gate_multicore/metal_host_t025.cpp'

    if out.resolve() != out or not out.is_dir():
        sys.exit('requires canonical .scratch/T025 directory')
    if any(Path(p).exists() for p in ('/dev/tenstorrent', '/dev/dri', '/dev/nvidia0', '/dev/kfd')):
        sys.exit('refusing to build with accelerator nodes exposed')

    exe = out / ('gate_multicore_physical' if mode == '--physical' else 'gate_multicore_offline')
    if exe.is_symlink():
        sys.exit(f'refusing symlink: {exe}')

    entries = json.loads((build / 'compile_commands.json').read_text())
    entry = next(e for e in entries if e['file'].endswith('/matmul_single_core.cpp'))
    args = shlex.split(entry['command'])
    flags = []
    i = 1
    while i < len(args):
        flag = args[i]
        if flag in ('-I', '-isystem', '-D'):
            flags += args[i:i + 2]
            i += 2
            continue
        if flag.startswith(('-I', '-D')):
            flags.append(flag)
        i += 1

    libdirs = [build / name for name in ('tt_metal', 'tt_stl', 'lib', 'tt_metal/third_party/umd/lib')]
    extra = ['-DT025_ENABLE_PHYSICAL=1'] if mode == '--physical' else []
    cmd = [
        args[0], *flags, '-std=c++20', '-O2', '-Wall', '-Wextra', '-Wno-missing-field-initializers', *extra,
        str(src), '-o', str(exe),
        *[f'-L{p}' for p in libdirs],
        *[f'-Wl,-rpath,{p}' for p in libdirs],
        '-ltt_metal', '-ltt_stl', '-ltt-umd', '-ltracy', '-pthread',
    ]
    print(shlex.join(cmd), flush=True)
    return subprocess.run(cmd, cwd=out, check=False).returncode


if __name__ == '__main__':
    sys.exit(main())
