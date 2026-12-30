#!/usr/bin/env python3
"""Link the T015 source with its physical gate enabled, in T017's offline sandbox."""
import json
from pathlib import Path
import shlex
import subprocess
import sys

lab = Path(__file__).resolve().parents[1]
out = lab / '.scratch/T017'
build = Path('/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal/build-arch')
exe = out / 'bfp2_long_physical'
if len(sys.argv) != 1 or out.resolve() != out or not out.is_dir() or exe.exists() or exe.is_symlink():
    sys.exit('requires canonical .scratch/T017 and a fresh executable path')
if any(Path(path).exists() for path in ('/dev/tenstorrent', '/dev/dri', '/dev/nvidia0', '/dev/kfd')):
    sys.exit('refusing to build with accelerator nodes exposed')
entry = next(e for e in json.loads((build / 'compile_commands.json').read_text())
             if e['file'].endswith('/matmul_single_core.cpp'))
args = shlex.split(entry['command'])
flags = []
i = 1
while i < len(args):
    flag = args[i]
    if flag in ('-I', '-isystem', '-D'):
        flags += args[i:i+2]
        i += 2
        continue
    if flag.startswith(('-I', '-D')):
        flags.append(flag)
    i += 1
libdirs = [build / name for name in ('tt_metal', 'tt_stl', 'lib', 'tt_metal/third_party/umd/lib')]
cmd = [args[0], *flags, '-std=c++20', '-O2', '-DT015_ENABLE_PHYSICAL=1',
       str(lab / 'probes/bfp2_long/main.cpp'), '-o', str(exe),
       *[f'-L{path}' for path in libdirs], *[f'-Wl,-rpath,{path}' for path in libdirs],
       '-ltt_metal', '-ltt_stl', '-ltt-umd', '-ltracy', '-pthread']
print(shlex.join(cmd), flush=True)
sys.exit(subprocess.run(cmd, cwd=out, check=False).returncode)
