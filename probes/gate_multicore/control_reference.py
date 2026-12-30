#!/usr/bin/env python3
"""Independent vectorized face-order BF16 reference for the C++ control conversion."""
import hashlib,json
from pathlib import Path
import numpy as np
import offline
root=Path(__file__).resolve().parents[2]; raw=(root/'.scratch/T022/gate.bfp2').read_bytes()
manifest=json.loads((root/'.scratch/T022/manifest.json').read_text())
assert hashlib.sha256(raw).hexdigest()==manifest['files']['gate.bfp2']['sha256']=='2529ce4b5000a6494103162df452090653bd68927d77fb1eecfcf103eb472811'
p=np.frombuffer(raw,'u1').reshape(-1,320)
f=offline.decode(p)
bits=(f.view('<u4')>>16).astype('<u2')
face=bits.reshape(-1,2,16,2,16).transpose(0,1,3,2,4).copy()
(root/'.scratch/T023/control-reference.bf16').write_bytes(face.tobytes())
print('independent control reference bytes',face.nbytes,'sha256',hashlib.sha256(face.tobytes()).hexdigest())
