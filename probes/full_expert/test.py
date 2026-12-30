#!/usr/bin/env python3
"""Deterministic, device-free fixture and schedule checks."""
import json, subprocess
from pathlib import Path
import numpy as np
import oracle as o
out=o.OUT
m=json.loads((out/'manifest.json').read_text())
for name,meta in m['files'].items():
 data=(out/name).read_bytes(); assert len(data)==meta['bytes'] and o.sha(data)==meta['sha256']
for r in (1,2,4,8,32):
 assert (out/f'input-r{r}.bf16').read_bytes()==(o.ROOT/f'.scratch/T022/input-r{r}.bf16').read_bytes()
 for kind in ('packed','stq'):
  for key,n in (('gate',2304),('up',2304),('hidden',2304),('output',5120)):
   a=np.fromfile(out/f'{key}-{kind}-r{r}.bf16',dtype='<u2').reshape(32,n)
   assert not np.any(a[r:])
# Exact halfway BF16 ties: lower even rounds down, lower odd rounds up.
a=np.array([0x3f808000,0x3f818000],dtype='<u4').view('<f4')
assert np.array_equal(o.bf(a),np.array([0x3f80,0x3f82],dtype='<u2'))
g=np.array([-100.,0.,20.],dtype=np.float32); u=np.array([20.,20.,-20.],dtype=np.float32)
y=o.activate(g,u); assert np.isfinite(y).all() and y[0]<=0 and y[1]==0 and -100<y[2]<-99
lines=subprocess.check_output([str(out/'plan')],text=True).splitlines()
actual=[tuple(map(int,line.split())) for line in lines]
expected=[(wave,*item['core'],item['nt']) for wave,items in enumerate(m['down_waves']) for item in items]
assert actual==expected and len(actual)==160
print('PASS: hashes, fixture inputs, padding, BF16 ties, clamps, two-wave mapping')
