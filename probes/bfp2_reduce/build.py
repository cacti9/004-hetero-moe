#!/usr/bin/env python3
"""Compile only the host executable against an existing TT Metal build; no device/JIT."""
import json, os, pathlib, shlex, subprocess, sys
lab = pathlib.Path(__file__).resolve().parents[2]
tt = pathlib.Path(os.environ.get('TT_METAL_HOME', '/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal')).resolve()
build = pathlib.Path(os.environ.get('TT_BUILD', str(tt / 'build-arch'))).resolve()
out = pathlib.Path(os.environ.get('TT_PROBE_OUT', str(lab / '.scratch/T011'))).resolve()
if not out.is_relative_to(lab / '.scratch') or out == lab / '.scratch':
    sys.exit('TT_PROBE_OUT must resolve to a subdirectory of the lab .scratch')
out.mkdir(parents=True, exist_ok=True)
db = json.loads((build / 'compile_commands.json').read_text())
entry = next(x for x in db if x['file'].endswith('/matmul_single_core.cpp'))
args = shlex.split(entry['command'])
# Keep the example's preprocessor and include environment, not its object output or source.
flags=[]; i=1
while i < len(args):
    x=args[i]
    if x in ('-I', '-isystem', '-D'):
        flags += [x,args[i+1]]; i+=2; continue
    if x.startswith(('-I','-D')): flags.append(x)
    i+=1
libs = [build/'tt_metal', build/'tt_stl', build/'lib', build/'tt_metal/third_party/umd/lib']
cmd = [args[0], *flags, '-std=c++20', '-O2', str(lab/'probes/bfp2_reduce/main.cpp'), '-o', str(out/'bfp2_reduce'), *['-L'+str(p) for p in libs], *['-Wl,-rpath,'+str(p) for p in libs], '-ltt_metal', '-ltt_stl', '-ltt-umd', '-ltracy', '-pthread']
env=os.environ.copy(); env['TMPDIR']=str(out)
print(shlex.join(cmd), flush=True); sys.exit(subprocess.run(cmd,env=env,cwd=lab).returncode)
