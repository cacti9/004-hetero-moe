from pathlib import Path
import shlex, subprocess
lab = Path(__file__).resolve().parents[2]
out = lab / '.scratch/tt-echo'
if any(Path('/dev', p).exists() for p in ('tenstorrent','nvidia0','dri','kfd')):
    raise SystemExit('use device-free sandbox')
args = shlex.split((lab/'.scratch/T025/build-offline.log').read_text().splitlines()[0])
args[args.index(str(lab/'probes/gate_multicore/metal_host_t025.cpp'))] = str(lab/'probes/tt_echo/echo.cpp')
args.extend(['-I',str(lab/'.scratch/expert-host'),'-lcrypto'])
for mode in ('offline','physical'):
    binary = out / ('tt_echo_' + mode)
    args[args.index('-o')+1] = str(binary)
    if mode=='physical': args.append('-DEXPERT_ENABLE_PHYSICAL=1')
    subprocess.run(args,check=True,cwd=out)
    if mode=='offline':
        with (out/'mock.log').open('w') as f: subprocess.run([binary,'--test'],check=True,stdout=f)
