#!/usr/bin/env python3
"""Reuse pinned T025 offline compiler flags; never run a physical device."""
import shlex, subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[2]; out=root/'.scratch/full-expert'
cmd=shlex.split((root/'.scratch/T025/build-offline.log').read_text().splitlines()[0])
old=str(root/'probes/gate_multicore/metal_host_t025.cpp')
assert old in cmd and '-o' in cmd
cmd[cmd.index(old)]=str(root/'probes/full_expert/metal_host.cpp')
cmd[cmd.index('-o')+1]=str(out/'metal_host')
print(shlex.join(cmd),flush=True)
subprocess.run(cmd,check=True,cwd=out)
subprocess.run([str(out/'metal_host')],check=True,cwd=out)
print('PASS host compiled, linked, device-free mapping smoke')
