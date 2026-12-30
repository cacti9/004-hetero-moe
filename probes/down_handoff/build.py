"""Re-use T121's link/cross checks with different source and output roots."""
import importlib.util
from pathlib import Path
import subprocess

src = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('t121',src.parent/'down_reuse/build.py')
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
b.HERE = src
b.OUT = out = b.LAB/'.scratch/T136'
if out.resolve()!=out or subprocess.check_output(['git','--no-optional-locks','-C',b.TT,'rev-parse','HEAD'],text=True).strip()!=b.PIN:
    raise SystemExit('unexpected checkout or output directory')
out.mkdir(parents=True,exist_ok=True)
b.kernels()
for cpu in (0,1,2):
    with (out/f'trisc{cpu}.txt').open('w') as log:
        subprocess.run([b.TT/'runtime/sfpi/compiler/bin/riscv-tt-elf-objdump','-drC',
                        out/f'kernel_objects/compute/trisc{cpu}.o'],check=True,stdout=log)
for obj in ('reader/ncrisck.o','writer/brisck.o','compute/trisc0.o','compute/trisc1.o','compute/trisc2.o'):
    old,new = (b.base.code(root/'kernel_objects'/obj) for root in (out.parent/'T121',out))
    same = old == new
    if same != (obj not in ('compute/trisc1.o','compute/trisc2.o')):
        raise ValueError(f'unexpected .text comparison: {obj}')
    print(f'PASS {obj} T121/T136 .text {len(old)}/{len(new)} equal={same}')
b.host()
print('PASS factory.so linked only')
